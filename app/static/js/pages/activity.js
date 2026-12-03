// Деталі плану (/activities/ID) з обраним і запрошеннями друзів (соціальний пакет).
// Приватність (H-01, SEC-004, затверджено): склад учасників, точне місце й координати сервер віддає лише
// організатору й підтвердженим учасникам (`details_visible`). Інші бачать кількість, місто й район.
// Учасник може відкликати заявку або вийти з плану; після виходу сервер одразу ховає приватні поля.
import { districtInfo, districtLine } from '../components/district-line.js';
import { h, icon, mount } from '../core/dom.js';
import { getState } from '../core/store.js';
import { activities as activitiesApi, requests as requestsApi, favorites as favoritesApi, invitations as invitationsApi, friendships as friendshipsApi, users as usersApi } from '../api/endpoints.js';
import { readPage } from '../api/pagination.js';
import { reviews as reviewsApi } from '../api/endpoints.js';
import { reportButton } from '../components/social-actions.js';
import { splitFriendships } from '../core/social-model.js';
import { isAborted } from '../api/client.js';
import { loading, doneLoading, errorState, emptyState } from '../components/states.js';
import { canSeeDetails, spotsLabel, activityHref } from '../components/activity-card.js';
import { openActivityForm } from '../components/activity-form.js';
import { schematicMap } from '../components/activity-map.js';
import { meetingPointMap } from '../components/leaflet-map.js';
import { confirmDialog } from '../components/dialog.js';
import { toast, toastError } from '../components/toast.js';
import { field, validate, showServerError, formError, submitButton, withBusy } from '../components/form.js';
import { count, formatLongDate, formatTime, initials, requestStatus, activityStatus, parseApiDate } from '../core/format.js';
import { navigate } from '../core/router.js';

const badge = (text, tone = '') => h('span', { class: `badge${tone ? ` badge-${tone}` : ''}` }, text);
const toneClass = (tone) => (tone === 'neutral' ? '' : tone);

function metaRow(iconName, label, value) {
  return h('div', { class: 'meta-row' }, icon(iconName), h('dt', { class: 'visually-hidden' }, label), h('dd', {}, value));
}

function hostActions(activity, reload) {
  const pending = (activity.requests || []).filter((r) => r.status === 'pending');
  const others = (activity.requests || []).filter((r) => r.status !== 'pending');
  const decide = async (button, request, status) => {
    try {
      await withBusy(button, () => requestsApi.decide(request.id, status));
      toast(status === 'accepted' ? `${request.user.name} тепер у складі` : 'Заявку відхилено');
      reload();
    } catch (error) { toastError(error.message); }
  };
  const requestItem = (r) => {
    const accept = h('button', { type: 'button', class: 'btn btn-primary btn-sm' }, h('span', { class: 'btn-label' }, 'Прийняти'));
    const reject = h('button', { type: 'button', class: 'btn btn-secondary btn-sm' }, h('span', { class: 'btn-label' }, 'Відхилити'));
    accept.addEventListener('click', () => decide(accept, r, 'accepted'));
    reject.addEventListener('click', () => decide(reject, r, 'rejected'));
    return h('li', { class: 'request-item' },
      h('span', { class: 'avatar', 'aria-hidden': 'true' }, initials(r.user.name)),
      h('div', { class: 'request-body' }, h('strong', {}, r.user.name), r.message ? h('p', { class: 'muted' }, r.message) : h('p', { class: 'muted' }, 'Без повідомлення')),
      h('div', { class: 'request-actions', role: 'group', 'aria-label': `Рішення щодо заявки: ${r.user.name}` }, accept, reject));
  };
  const remove = h('button', { type: 'button', class: 'btn btn-ghost' }, icon('trash-2'), 'Скасувати план');
  remove.addEventListener('click', async () => {
    const ok = await confirmDialog({ title: 'Скасувати план?', message: 'Учасники більше не зможуть приєднатися. Цю дію не можна скасувати.', confirmLabel: 'Скасувати план', danger: true });
    if (!ok) return;
    try { await activitiesApi.remove(activity.id); toast('План скасовано'); navigate('/my-activities'); } catch (error) { toastError(error.message); }
  });
  const open = (activity.status ?? 'open') === 'open';
  const started = (parseApiDate(activity.starts_at)?.getTime() ?? Infinity) <= Date.now();
  const complete = h('button', { type: 'button', class: 'btn btn-secondary' }, icon('check'), 'Завершити план');
  complete.addEventListener('click', async () => {
    const ok = await confirmDialog({ title: 'Завершити план?', message: 'Учасники зможуть залишити відгуки одне одному. Після завершення план не можна редагувати.', confirmLabel: 'Завершити' });
    if (!ok) return;
    try { await withBusy(complete, () => activitiesApi.complete(activity.id)); toast('План завершено'); reload(); } catch (error) { toastError(error.message); }
  });
  return h('div', { class: 'stack' },
    h('div', { class: 'action-row' },
      open && started ? complete : null,
      h('a', { class: 'btn btn-primary', href: `/chats?activity_id=${activity.id}` }, icon('message-circle'), 'Чат плану'),
      open ? h('button', { type: 'button', class: 'btn btn-secondary', on: { click: () => openActivityForm({ activity, onSaved: reload }) } }, icon('pencil'), 'Редагувати') : null,
      open ? remove : null),
    h('section', { class: 'stack', 'aria-labelledby': 'requests-title' },
      h('h2', { id: 'requests-title', class: 'h3' }, `Заявки${pending.length ? ` (${pending.length})` : ''}`),
      pending.length ? h('ul', { class: 'request-list', role: 'list' }, pending.map(requestItem)) : h('p', { class: 'muted' }, 'Нових заявок немає.'),
      others.length ? h('details', { class: 'history' }, h('summary', {}, `Розглянуті (${others.length})`),
        h('ul', { class: 'request-list', role: 'list' }, others.map((r) => h('li', { class: 'request-item' },
          h('span', { class: 'avatar avatar-sm', 'aria-hidden': 'true' }, initials(r.user.name)),
          h('div', { class: 'request-body' }, h('strong', {}, r.user.name)),
          badge(requestStatus(r.status).label, toneClass(requestStatus(r.status).tone)))))) : null));
}

/** Кнопка «В обране». Початковий стан — з першої сторінки GET /api/me/favorites (до 50 планів). */
function favoriteButton(activity) {
  let saved = false;
  const label = h('span', {}, 'В обране');
  const button = h('button', { type: 'button', class: 'btn btn-ghost', 'aria-pressed': 'false' }, icon('heart'), label);
  const sync = () => { button.setAttribute('aria-pressed', String(saved)); label.textContent = saved ? 'В обраному' : 'В обране'; button.classList.toggle('is-saved', saved); };
  favoritesApi.list(new URLSearchParams({ limit: '50', offset: '0' }))
    .then((data) => { saved = readPage(data).items.some((f) => f.id === activity.id); sync(); })
    .catch(() => { /* стан невідомий — лишаємо «В обране» */ });
  button.addEventListener('click', async () => {
    button.disabled = true;
    try {
      if (saved) await favoritesApi.remove(activity.id); else await favoritesApi.add(activity.id);
      saved = !saved;
      sync();
      toast(saved ? 'Додано в обране' : 'Прибрано з обраного');
    } catch (error) { toastError(error.message); } finally { button.disabled = false; }
  });
  return button;
}

/**
 * Запрошення друзів у план (організатор): стан кнопок — з GET /api/activities/{id}/invitations,
 * дії — ідемпотентні PUT/DELETE. Запрошення не займає місця й не відкриває геопошук чи груповий чат.
 */
function invitePanel(activity) {
  const body = h('div', { class: 'stack' });
  const section = h('section', { class: 'stack', 'aria-labelledby': 'invite-title' },
    h('h2', { id: 'invite-title', class: 'h3' }, 'Запросити друзів'),
    h('p', { class: 'muted small' }, activity.visibility === 'private'
      ? 'План приватний: його бачать лише запрошені, учасники та ти.'
      : 'Запрошені отримають доступ до картки плану й зможуть подати заявку.'),
    body);
  const load = async () => {
    loading(body, 'Завантажуємо друзів', 1);
    try {
      const first50 = new URLSearchParams({ limit: '50', offset: '0' });
      const [page, invited] = await Promise.all([friendshipsApi.list(first50), invitationsApi.list(activity.id, first50)]);
      const invitedIds = new Set(readPage(invited).items.map((i) => i.user_id));
      const friends = splitFriendships(readPage(page).items).friends;
      const people = await Promise.all(friends.map((f) => usersApi.get(f.user_id).catch(() => null)));
      doneLoading(body);
      const rows = friends.map((f, i) => ({ id: f.user_id, name: people[i]?.name })).filter((p) => p.name);
      if (!rows.length) { mount(body, h('p', { class: 'muted' }, 'Друзів поки немає. ', h('a', { href: '/people' }, 'Знайти людей'))); return; }
      mount(body, h('ul', { class: 'person-list', role: 'list' }, rows.map((p) => {
        let invited = invitedIds.has(p.id);
        const button = h('button', { type: 'button', class: 'btn btn-secondary btn-sm', 'aria-pressed': String(invited) }, invited ? 'Скасувати запрошення' : 'Запросити', h('span', { class: 'visually-hidden' }, `: ${p.name}`));
        button.addEventListener('click', async () => {
          button.disabled = true;
          try {
            if (invited) await invitationsApi.remove(activity.id, p.id); else await invitationsApi.add(activity.id, p.id);
            invited = !invited;
            button.firstChild.textContent = invited ? 'Скасувати запрошення' : 'Запросити';
            button.setAttribute('aria-pressed', String(invited));
            toast(invited ? `${p.name} запрошено` : 'Запрошення скасовано');
          } catch (error) { toastError(error.message); } finally { button.disabled = false; }
        });
        return h('li', { class: 'person-row' }, h('span', { class: 'avatar avatar-sm', 'aria-hidden': 'true' }, initials(p.name)), h('span', { class: 'person-row-main' }, p.name), button);
      })));
    } catch (error) {
      doneLoading(body);
      mount(body, errorState(error, load, { headingLevel: 'h3' }));
    }
  };
  load();
  return section;
}

/**
 * Відгуки після завершеного плану (FR-040): учасник оцінює інших учасників і організатора 1–5 з необовʼязковим
 * текстом. Сервер перевіряє спільну участь і повтор (409 duplicate_review); блок приховує сторону.
 */
function reviewPanel(activity, me) {
  const others = (activity.participants || []).filter((p) => p.id !== me.id);
  if (!others.length) return null;
  const card = (p) => {
    const name = `rating-${p.id}`;
    const radios = h('div', { class: 'rating-input', role: 'radiogroup', 'aria-label': `Оцінка для ${p.name}` },
      [1, 2, 3, 4, 5].map((n) => h('label', { class: 'rating-option' }, h('input', { type: 'radio', name, value: n, required: true }), h('span', {}, `${n}★`))));
    const text = h('textarea', { class: 'textarea', name: 'body', rows: 2, maxlength: 1000, 'aria-label': `Відгук для ${p.name} (необовʼязково)`, placeholder: 'Як пройшла зустріч? (необовʼязково)' });
    const submit = submitButton('Надіслати відгук', { variant: 'secondary' });
    const form = h('form', { class: 'stack review-form', novalidate: true }, h('strong', {}, p.name, p.role === 'host' ? ' · організатор' : ''), radios, text, formError(), h('div', {}, submit));
    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      const rating = Number(form.querySelector(`input[name="${name}"]:checked`)?.value);
      if (!rating) { showServerError(form, { message: 'Обери оцінку від 1 до 5.' }); return; }
      try {
        await withBusy(submit, () => reviewsApi.create(activity.id, { subject_id: p.id, rating, body: text.value.trim() || null }));
        mount(form, h('p', { class: 'muted' }, icon('check', 'icon icon-sm'), ` Відгук для ${p.name} надіслано.`));
      } catch (error) {
        if (error.status === 409) mount(form, h('p', { class: 'muted' }, `${p.name}: ${error.message}`));
        else showServerError(form, error);
      }
    });
    return h('li', { class: 'card' }, form);
  };
  return h('section', { class: 'stack', 'aria-labelledby': 'review-title' },
    h('h2', { id: 'review-title', class: 'h3' }, 'Оціни учасників'),
    h('p', { class: 'muted small' }, 'Оцінки формують рейтинг у профілі. Відгук можна залишити один раз для кожної людини.'),
    h('ul', { class: 'person-list', role: 'list' }, others.map(card)));
}

function joinPanel(activity, reload) {
  const { me } = getState();
  const here = activityHref(activity.id);
  const statusInfo = activityStatus(activity.status);
  const started = (parseApiDate(activity.starts_at)?.getTime() ?? 0) <= Date.now();
  if (statusInfo && activity.status !== 'open') return h('p', { class: 'alert alert-info' }, icon('info'), h('div', {}, `План ${statusInfo.label.toLowerCase()}.`));
  if (!me) {
    return h('div', { class: 'stack' },
      h('a', { class: 'btn btn-primary btn-block', href: `/welcome?auth=login&next=${encodeURIComponent(here)}` }, icon('log-in'), 'Увійди, щоб подати заявку'),
      h('p', { class: 'muted small' }, 'Немає акаунта? ', h('a', { href: `/welcome?auth=signup&next=${encodeURIComponent(here)}` }, 'Зареєструйся за хвилину')));
  }
  if (activity.my_request_status === 'accepted') {
    const leave = h('button', { type: 'button', class: 'btn btn-ghost btn-block' }, icon('log-out'), 'Вийти з плану');
    leave.addEventListener('click', async () => {
      const ok = await confirmDialog({ title: 'Вийти з плану?', message: 'Ти втратиш доступ до чату й точного місця зустрічі. Повернутися можна лише новою заявкою, якщо організатор її прийме.', confirmLabel: 'Вийти', danger: true });
      if (!ok) return;
      try {
        await withBusy(leave, () => activitiesApi.removeParticipant(activity.id, me.id));
        toast('Ти вийшов(-ла) з плану');
        reload();
      } catch (error) { toastError(error.message); }
    });
    return h('div', { class: 'stack' },
      h('p', { class: 'alert alert-info' }, icon('check'), h('div', {}, h('strong', {}, 'Ти в складі'), 'Деталі зустрічі обговорюйте в чаті плану.')),
      h('a', { class: 'btn btn-primary btn-block', href: `/chats?activity_id=${activity.id}` }, icon('message-circle'), 'Відкрити чат'),
      started ? null : leave);
  }
  if (activity.my_request_status) {
    const st = requestStatus(activity.my_request_status);
    const pending = activity.my_request_status === 'pending';
    const ended = ['left', 'removed'].includes(activity.my_request_status);
    const info = h('p', { class: 'alert alert-info' }, icon('info'), h('div', {}, h('strong', {}, ended ? st.label : `Твоя заявка: ${st.label.toLowerCase()}`),
      pending ? 'Організатор отримав заявку. Рішення з’явиться в «Моїх планах».' : '',
      ended ? 'Точне місце й чат плану тобі більше не доступні.' : ''));
    if (!pending || !activity.my_request_id || started) return info;
    const withdraw = h('button', { type: 'button', class: 'btn btn-ghost btn-block' }, icon('x'), 'Відкликати заявку');
    withdraw.addEventListener('click', async () => {
      const ok = await confirmDialog({ title: 'Відкликати заявку?', message: 'Організатор більше не побачить її серед нових. Повторно подати заявку на цей план не вийде.', confirmLabel: 'Відкликати', danger: true });
      if (!ok) return;
      try {
        await withBusy(withdraw, () => requestsApi.decide(activity.my_request_id, 'withdrawn'));
        toast('Заявку відкликано');
        reload();
      } catch (error) { toastError(error.message); }
    });
    return h('div', { class: 'stack' }, info, withdraw);
  }
  if (started) return h('p', { class: 'alert alert-info' }, icon('clock'), h('div', {}, 'План уже почався, тож нові заявки не приймаються.'));
  if (activity.spots_left <= 0) return h('p', { class: 'alert alert-info' }, icon('lock'), h('div', {}, 'Усі місця вже зайняті.'));

  const message = field({ label: 'Повідомлення організатору', name: 'message', type: 'textarea', optional: true, maxlength: 500, rows: 3, placeholder: 'Наприклад: «Граю вперше, але дуже хочу спробувати»' });
  const submit = submitButton('Подати заявку', { block: true });
  const errorBox = formError();
  const form = h('form', { class: 'stack', novalidate: true }, message.el, errorBox, submit);
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!validate(form)) return;
    try {
      await withBusy(submit, () => activitiesApi.requestJoin(activity.id, form.elements.message.value.trim()));
      toast('Заявку надіслано організатору');
      reload();
    } catch (error) { showServerError(form, error); }
  });
  return form;
}

export function renderActivity(container, id) {
  const root = h('div', { class: 'page container activity-page' });
  container.append(root);
  if (!id) {
    mount(root, emptyState({ iconName: 'search', title: 'План не знайдено', text: 'Перевір посилання або повернись до каталогу.', action: h('a', { class: 'btn btn-primary', href: '/explore' }, 'До всіх планів'), headingLevel: 'h1' }));
    return undefined;
  }
  const load = async () => {
    loading(root, 'Завантажуємо план', 1);
    let activity;
    try { activity = await activitiesApi.get(id); } catch (error) {
      if (isAborted(error)) return;
      doneLoading(root);
      mount(root, error.status === 404
        ? emptyState({ iconName: 'search', title: 'План не знайдено або доступ обмежено', text: 'Можливо, його скасували.', action: h('a', { class: 'btn btn-primary', href: '/explore' }, 'До всіх планів'), headingLevel: 'h1' })
        : errorState(error, load));
      return;
    }
    doneLoading(root);
    document.title = `${activity.title} — LinkUp`;
    const { me } = getState();
    const isHost = me && activity.host?.id === me.id;
    const insider = canSeeDetails(activity, me);
    const st = activityStatus(activity.status);
    const spots = spotsLabel(activity);
    const participants = activity.participants || [];

    mount(root,
      h('a', { class: 'back-link', href: '/explore' }, icon('arrow-left', 'icon icon-sm'), 'До всіх планів'),
      h('div', { class: 'activity-layout' },
        h('article', { class: 'activity-main stack', 'aria-labelledby': 'activity-title' },
          h('div', { class: 'badges' }, districtInfo(activity.district_id) ? h('span', { class: 'district-tag' }, districtLine(activity.district_id), `${districtInfo(activity.district_id).name} район`) : null, badge(activity.category?.name || 'План', 'primary'), st && activity.status !== 'open' ? badge(st.label, toneClass(st.tone)) : null, isHost ? badge('Ти організатор', 'highlight') : null, activity.visibility === 'private' ? badge('Приватний план') : null),
          h('h1', { id: 'activity-title' }, activity.title),
          h('p', { class: 'activity-when' },
            h('time', { class: 'activity-time', datetime: activity.starts_at || null }, formatTime(activity.starts_at)),
            h('span', {}, formatLongDate(activity.starts_at))),
          h('dl', { class: 'meta-list' },
            metaRow('clock', 'Час', `${formatTime(activity.starts_at)} за київським часом`),
            metaRow('map-pin', 'Місце', insider && activity.location ? `${activity.city} · ${activity.location}` : activity.city),
            metaRow('users', 'Учасники', `${count(activity.participant_count, ['учасник', 'учасники', 'учасників'])} з ${activity.max_participants}${spots ? ` · ${spots.toLowerCase()}` : ''}`)),
          !insider ? h('p', { class: 'muted small' }, icon('lock', 'icon icon-sm inline-icon'), 'Точне місце зустрічі й імена учасників бачать організатор і підтверджені учасники.') : null,
          insider && Number.isFinite(activity.latitude) && Number.isFinite(activity.longitude) ? meetingPointMap({ activity, fallback: () => schematicMap({ items: [activity], title: 'Точка зустрічі' }) }) : null,
          me && insider && activity.status === 'completed' ? reviewPanel(activity, me) : null,
          activity.description ? h('section', { class: 'stack', 'aria-labelledby': 'about-title' }, h('h2', { id: 'about-title', class: 'h3' }, 'Про план'), h('p', { class: 'activity-desc' }, activity.description)) : null,
          h('section', { class: 'stack', 'aria-labelledby': 'people-title' },
            h('h2', { id: 'people-title', class: 'h3' }, 'Хто йде'),
            h('div', { class: 'person' },
              h('span', { class: 'avatar', 'aria-hidden': 'true' }, initials(activity.host?.name)),
              h('div', {}, h('strong', {}, activity.host?.name || ''), h('p', { class: 'muted small' }, 'Організатор'))),
            insider
              ? h('ul', { class: 'people', role: 'list' }, participants.filter((p) => p.role !== 'host').map((p) => h('li', { class: 'person' },
                h('span', { class: 'avatar avatar-sm', 'aria-hidden': 'true' }, initials(p.name)), h('span', {}, p.name))))
              : h('p', { class: 'muted small' }, activity.participant_count > 1 ? `Ще ${count(activity.participant_count - 1, ['учасник', 'учасники', 'учасників'])}. Імена бачать лише учасники плану.` : 'Поки що приєднався лише організатор.'))),
        h('aside', { class: 'activity-aside panel stack', 'aria-label': 'Дії' },
          isHost ? hostActions(activity, load) : joinPanel(activity, load),
          me ? favoriteButton(activity) : null,
          me && !isHost ? reportButton({ target_activity_id: activity.id }, activity.title) : null,
          isHost && (activity.status ?? 'open') === 'open' ? invitePanel(activity) : null)));
  };
  load();
  return undefined;
}
