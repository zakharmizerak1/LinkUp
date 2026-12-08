// Сторінка плану /activities/ID: деталі, заявка на участь, керування для організатора.
// Точне місце й імена учасників сервер віддає лише організатору та прийнятим учасникам.
// Кнопки показуємо лише тоді, коли сервер дозволить дію: після початку плану заявки
// не приймають, не відхиляють і не скасовують (require_open в backend/routers/requests.py).
import { h, icon, mount } from '../core/dom.js';
import { getState } from '../core/store.js';
import { navigate } from '../core/router.js';
import { count, formatTime, formatLongDate, formatDate, requestStatus, activityStatus } from '../core/format.js';
import { api } from '../api.js';
import { categoryName, spotsLabel } from '../components/activity-card.js';
import { districtInfo, districtLine } from '../components/district-line.js';
import { loading, doneLoading, errorState } from '../components/states.js';
import { openActivityForm } from '../components/activity-form.js';
import { actionButton } from '../components/action-button.js';
import { toast, toastError } from '../components/toast.js';
import { avatar } from '../components/avatar.js';
import { pointMap } from '../components/map.js';

const badge = (text, tone = 'neutral') => h('span', { class: `badge badge-${tone}` }, text);
const metaRow = (iconName, label, value) => h('div', { class: 'meta-row' }, icon(iconName), h('dt', { class: 'visually-hidden' }, label), h('dd', {}, value));

/** Чи можна ще змінювати заявки: план відкритий і не почався. */
const acceptsChanges = (activity) => activity.status === 'open' && !activity.is_past;

/** Заявки на участь (бачить лише організатор). Рішення приймається атомарно на сервері. */
function requestsPanel(activity, reload) {
  const body = h('div', {});
  const load = async () => {
    loading(body, 'Завантажуємо заявки', 1);
    try {
      const requests = await api(`/activities/${activity.id}/requests`);
      doneLoading(body);
      if (!requests.length) { mount(body, h('p', { class: 'muted small' }, 'Заявок поки немає.')); return; }
      mount(body, h('ul', { class: 'request-list', role: 'list' }, requests.map((r) => {
        const status = requestStatus(r.status);
        const decide = (value) => () => api(`/requests/${r.id}`, { method: 'PATCH', body: { status: value } });
        return h('li', { class: 'request-item' }, avatar(r.user, 'sm'),
          h('div', { class: 'stack-xs' },
            h('p', {}, h('a', { href: `/people/${r.user.id}` }, h('strong', {}, r.user.name)), h('span', { class: 'muted small' }, ` · ${r.user.age} р.`)),
            r.message ? h('p', {}, r.message) : null,
            badge(status.label, status.tone)),
          r.status === 'pending' && acceptsChanges(activity)
            ? h('div', { class: 'request-actions' },
              actionButton('Прийняти', 'btn btn-primary btn-sm', decide('accepted'), reload),
              actionButton('Відхилити', 'btn btn-secondary btn-sm', decide('rejected'), reload))
            : null);
      })));
    } catch (error) {
      doneLoading(body);
      mount(body, errorState(error, load, { headingLevel: 'h3' }));
    }
  };
  load();
  return h('section', { class: 'stack', 'aria-labelledby': 'requests-title' }, h('h2', { id: 'requests-title', class: 'h3' }, 'Заявки'), body);
}

function hostPanel(activity, reload) {
  const base = `/activities/${activity.id}`;
  const open = activity.status === 'open';
  return h('div', { class: 'stack' },
    h('p', { class: 'muted small' }, 'Ти організатор цього плану.'),
    acceptsChanges(activity)
      ? h('button', { type: 'button', class: 'btn btn-secondary btn-block', on: { click: () => openActivityForm({ activity, onSaved: reload }) } }, icon('pencil'), 'Редагувати')
      : null,
    open && activity.is_past
      ? actionButton('Позначити завершеним', 'btn btn-primary btn-block', () => api(`${base}/complete`, { method: 'POST' }), reload)
      : null,
    actionButton('Видалити план', 'btn btn-ghost btn-block', () => api(base, { method: 'DELETE' }), () => { toast('План видалено'); navigate('/my-activities'); },
      'План і всі заявки буде видалено назавжди.'));
}

function joinPanel(activity, reload) {
  const base = `/activities/${activity.id}/requests`;
  if (!getState().me) {
    const next = encodeURIComponent(location.pathname);
    return h('div', { class: 'stack' }, h('p', {}, 'Увійди, щоб подати заявку.'),
      h('a', { class: 'btn btn-primary btn-block', href: `/login?next=${next}` }, 'Увійти'),
      h('a', { class: 'btn btn-secondary btn-block', href: `/register?next=${next}` }, 'Створити акаунт'));
  }
  const cancel = (label) => actionButton(label, 'btn btn-secondary btn-block', () => api(`${base}/mine`, { method: 'DELETE' }), reload);
  const canChange = acceptsChanges(activity);
  if (activity.my_role === 'pending') {
    return canChange
      ? h('div', { class: 'stack' }, h('p', {}, 'Заявку надіслано. Чекаємо рішення організатора.'), cancel('Скасувати заявку'))
      : h('p', { class: 'muted' }, 'План уже почався, а заявку так і не розглянули.');
  }
  if (activity.my_role === 'accepted') return h('div', { class: 'stack' }, h('p', {}, 'Тебе прийнято. Точне місце — в деталях плану.'), canChange ? cancel('Скасувати участь') : null);
  if (activity.my_role === 'rejected') return h('p', { class: 'muted' }, 'Організатор відхилив заявку.');
  if (!canChange) return h('p', { class: 'muted' }, 'Цей план уже відбувся.');
  if (activity.free_places <= 0) return h('p', { class: 'muted' }, 'Вільних місць немає.');

  const message = h('textarea', { class: 'textarea', id: 'join-message', name: 'message', maxlength: 300, rows: 3, placeholder: 'Кілька слів про себе (необов’язково)' });
  const submit = h('button', { type: 'submit', class: 'btn btn-primary btn-block' }, 'Подати заявку');
  const form = h('form', { class: 'stack' }, h('label', { class: 'field-label', for: 'join-message' }, 'Повідомлення організатору'), message, submit);
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    submit.disabled = true;
    try {
      await api(base, { method: 'POST', body: { message: message.value.trim() } });
      toast('Заявку надіслано');
      reload();
    } catch (error) {
      toastError(error.message);
      submit.disabled = false;
    }
  });
  return form;
}

/** Заголовок: район, категорія, назва, час, місце, кількість учасників і карта. */
function activityHeader(activity) {
  const district = districtInfo(activity.district_id);
  const status = activityStatus(activity.status);
  const spots = spotsLabel(activity);
  const taken = activity.max_participants - activity.free_places;
  return [
    h('div', { class: 'badges' },
      district ? h('span', { class: 'district-tag' }, districtLine(activity.district_id), `${district.name} район`) : null,
      badge(categoryName(activity.category_id), 'primary'),
      activity.status !== 'open' ? badge(status.label, status.tone) : null),
    h('h1', { id: 'activity-title' }, activity.title),
    h('p', { class: 'activity-when' },
      h('time', { class: 'activity-time', datetime: activity.starts_at }, formatTime(activity.starts_at)),
      h('span', {}, formatLongDate(activity.starts_at))),
    h('dl', { class: 'meta-list' },
      metaRow('clock', 'Час', `${formatDate(activity.starts_at)}, ${formatTime(activity.starts_at)} за київським часом`),
      metaRow('map-pin', 'Місце', activity.location || `${district?.name || 'Львів'} район · точне місце бачать учасники`),
      metaRow('users', 'Учасники', `${count(taken, ['людина', 'людини', 'людей'])} з ${activity.max_participants}${spots ? ` · ${spots.toLowerCase()}` : ''}`)),
    pointMap(activity.point, activity.title),
  ];
}

/** «Хто йде»: організатор і прийняті учасники (імена бачать лише ті, хто увійшов). */
function peopleSection(activity, me) {
  return h('section', { class: 'stack', 'aria-labelledby': 'people-title' },
    h('h2', { id: 'people-title', class: 'h3' }, 'Хто йде'),
    h('div', { class: 'person' }, avatar({ ...activity.host, has_avatar: false }),
      h('div', {}, me ? h('a', { href: `/people/${activity.host.id}` }, h('strong', {}, activity.host.name)) : h('strong', {}, activity.host.name),
        h('p', { class: 'muted small' }, 'Організатор'))),
    activity.participants.length
      ? h('ul', { class: 'people', role: 'list' }, activity.participants.map((p) => h('li', { class: 'person' },
        avatar(p, 'sm'), h('a', { href: `/people/${p.id}` }, p.name))))
      : h('p', { class: 'muted small' }, me ? 'Поки що прийнятих учасників немає.' : 'Імена учасників бачать лише користувачі, які увійшли.'));
}

export function renderActivity(container, id) {
  const root = h('section', { class: 'page container activity-page' });
  container.append(root);
  let reloaded = false;
  const load = async () => {
    loading(root, 'Завантажуємо план', 1);
    let activity;
    try {
      activity = await api(`/activities/${id}`);
    } catch (error) {
      doneLoading(root);
      mount(root, errorState(error, load));
      return;
    }
    doneLoading(root);
    document.title = `${activity.title} — LinkUp`;
    const { me } = getState();
    const isHost = Boolean(me) && activity.host.id === me.id;
    const insider = isHost || activity.my_role === 'accepted';

    mount(root,
      h('a', { class: 'back-link', href: '/explore' }, icon('arrow-left', 'icon icon-sm'), 'До всіх планів'),
      h('div', { class: 'activity-layout' },
        h('article', { class: 'activity-main stack', 'aria-labelledby': 'activity-title' },
          activityHeader(activity),
          activity.description ? h('section', { class: 'stack', 'aria-labelledby': 'about-title' },
            h('h2', { id: 'about-title', class: 'h3' }, 'Про план'), h('p', { class: 'activity-desc' }, activity.description)) : null,
          peopleSection(activity, me),
          isHost ? requestsPanel(activity, load) : null),
        h('aside', { class: 'activity-aside panel stack', 'aria-label': 'Дії', tabindex: '-1' },
          isHost ? hostPanel(activity, load) : joinPanel(activity, load),
          !insider && me ? h('p', { class: 'muted small' }, icon('lock', 'icon icon-sm inline-icon'), 'Точне місце зустрічі відкриється після підтвердження заявки.') : null)));
    // Після дії сторінку перемальовано разом із кнопкою, на якій був фокус. Повертаємо його в панель дій,
    // щоб користувач клавіатури не опинявся на початку сторінки.
    if (reloaded && document.activeElement === document.body) root.querySelector('.activity-aside').focus({ preventScroll: true });
    reloaded = true;
  };
  load();
}
