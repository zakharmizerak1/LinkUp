// «Люди» (/people): рекомендації зі збігом інтересів, каталог із фільтрами й пагінацією та профіль за ?user=ID.
// Каталог — GET /api/users (лише видимі профілі із завершеною анкетою, без заблокованих), рекомендації —
// GET /api/recommendations/users, профіль — GET /api/users/{id} (ProfileCard {id,name,bio,age,district_id}).
// Фільтри не потрапляють в URL: критерії на кшталт віку чи часу не мають осідати в історії й журналах.
import { h, icon, mount, announce } from '../core/dom.js';
import { getState } from '../core/store.js';
import { users as usersApi, reviews as reviewsApi } from '../api/endpoints.js';
import { isAborted } from '../api/client.js';
import { readPage } from '../api/pagination.js';
import { loadLookups } from '../api/profile.js';
import { loadMore } from '../components/load-more.js';
import { loading, doneLoading, emptyState, errorState } from '../components/states.js';
import { field, chipGroup, checkedIds } from '../components/form.js';
import { relationActions, loadRelations, reportButton } from '../components/social-actions.js';
import { count } from '../core/format.js';
import { peopleParams, FORMATS, ratingSummary } from '../core/social-model.js';
import { formatShortDate } from '../core/format.js';
import { signInGate } from './gate.js';
import { avatarEl, galleryFor } from '../components/photos.js';
import { districtInfo } from '../components/district-line.js';
import { searchHistoryPanel } from '../components/search-history.js';

const positiveInt = (v) => (/^[1-9]\d{0,9}$/.test(v || '') ? Number(v) : null);
const districtName = (lookups, id) => lookups?.districts?.find((d) => d.id === id)?.name;
const PEOPLE = ['людину', 'людини', 'людей'];
/** Відгуки про людину (FR-013): Page<Review>; автор — за дозволеним профілем, інакше без імені. */
function reviewsSection(person) {
  const body = h('div', {});
  const stars = (n) => h('span', { class: 'stars', 'aria-label': `Оцінка ${n} з 5` }, '★'.repeat(n), h('span', { class: 'stars-off', 'aria-hidden': 'true' }, '★'.repeat(5 - n)));
  const names = new Map();
  const nameOf = (id) => { if (!names.has(id)) names.set(id, usersApi.get(id).then((u) => u.name).catch(() => null)); return names.get(id); };
  const row = async (r) => h('li', { class: 'card review' },
    h('div', { class: 'review-head' }, stars(r.rating), h('span', { class: 'muted small' }, `${(await nameOf(r.author_id)) || 'Учасник'} · ${formatShortDate(r.created_at)}`)),
    r.body ? h('p', { class: 'review-body' }, r.body) : null);
  const load = async () => {
    loading(body, 'Завантажуємо відгуки', 1);
    try {
      const fetchPage = (offset) => reviewsApi.forUser(person.id, new URLSearchParams({ limit: '10', offset: String(offset) }));
      const first = readPage(await fetchPage(0));
      const ul = h('ul', { class: 'review-list', role: 'list' }, await Promise.all(first.items.map(row)));
      doneLoading(body);
      const more = loadMore({ fetchPage, append: async (items) => ul.append(...await Promise.all(items.map(row))) });
      more.setNext(first.next);
      mount(body, first.items.length ? h('div', { class: 'stack' }, ul, more.node) : h('p', { class: 'muted' }, 'Відгуків поки немає. Вони зʼявляються після спільних завершених планів.'));
    } catch (error) { doneLoading(body); mount(body, errorState(error, load, { headingLevel: 'h3' })); }
  };
  load();
  const summary = ratingSummary(person);
  return h('section', { class: 'stack', 'aria-labelledby': 'reviews-title' },
    h('h2', { id: 'reviews-title', class: 'h3' }, 'Відгуки', summary ? h('span', { class: 'rating-badge' }, ` ★ ${summary}`) : null), body);
}

/** Історія завершених планів (FR-012): видно, лише якщо людина відкрила її в налаштуваннях приватності. */
function historySection(person) {
  const body = h('div', {});
  const section = h('section', { class: 'stack', 'aria-labelledby': 'history-title' }, h('h2', { id: 'history-title', class: 'h3' }, 'Спільні плани в минулому'), body);
  const load = async () => {
    loading(body, 'Завантажуємо історію', 1);
    try {
      const fetchPage = (offset) => usersApi.history(person.id, new URLSearchParams({ limit: '6', offset: String(offset) }));
      const first = readPage(await fetchPage(0));
      doneLoading(body);
      const list = h('ul', { class: 'review-list', role: 'list' }, first.items.map((a) => h('li', {}, h('a', { href: `/activities/${a.id}` }, a.title), h('span', { class: 'muted small' }, ` · ${formatShortDate(a.starts_at)}`))));
      const more = loadMore({ fetchPage, append: (items) => list.append(...items.map((a) => h('li', {}, h('a', { href: `/activities/${a.id}` }, a.title)))) });
      more.setNext(first.next);
      mount(body, first.items.length ? h('div', { class: 'stack' }, list, more.node) : h('p', { class: 'muted' }, 'Завершених планів поки немає.'));
    } catch (error) {
      if (error.status === 404) { section.remove(); return; } // історію приховано — не показуємо розділ зовсім
      doneLoading(body);
      mount(body, errorState(error, load, { headingLevel: 'h3' }));
    }
  };
  load();
  return section;
}

const NO_RELATIONS = () => ({ friendships: [], blocks: [], available: false });

function personMeta(person, lookups) {
  return [
    Number.isInteger(person.age) ? `${person.age} р.` : null,
    districtName(lookups, person.district_id),
    person.city || null,
  ].filter(Boolean).join(' · ');
}

/** Картка людини в каталозі. */
function personCard(person, ctx) {
  const actionsSlot = h('div', {});
  const renderActions = () => mount(actionsSlot, ctx.relations.available
    ? relationActions({ userId: person.id, name: person.name, relations: ctx.relations, compact: true, onChange: renderActions })
    : null);
  renderActions();
  const meta = personMeta(person, ctx.lookups);
  const line = districtInfo(person.district_id);
  return h('li', { class: `card person-card${line ? ` line-${line.slug}` : ''}` },
    h('div', { class: 'person-card-head' },
      avatarEl(person.name, person.avatar_url, '', person.district_id),
      h('div', { class: 'stack-xs' },
        h('h3', { class: 'h4' }, h('a', { href: `/people?user=${person.id}` }, person.name)),
        meta ? h('p', { class: 'muted small' }, meta) : null)),
    person.bio ? h('p', { class: 'person-bio' }, person.bio) : null,
    actionsSlot);
}

/** Відсоток збігу інтересів як доступний індикатор. */
function matchMeter(percent) {
  const value = Math.max(0, Math.min(100, Math.round(Number(percent) || 0)));
  const fill = h('span', { class: 'match-fill' });
  fill.style.inlineSize = `${value}%`;
  return h('div', { class: 'match' },
    h('span', { class: 'match-label' }, `Збіг інтересів ${value}%`),
    h('span', { class: 'match-track', role: 'meter', 'aria-valuemin': '0', 'aria-valuemax': '100', 'aria-valuenow': String(value), 'aria-label': 'Збіг інтересів' }, fill));
}

function recommendationCard(rec, ctx) {
  const common = Array.isArray(rec.common_interests)
    ? rec.common_interests.map((x) => (x && typeof x === 'object' ? x.name : x)).filter(Boolean).join(', ')
    : Number.isInteger(rec.common_interests) ? count(rec.common_interests, ['спільний інтерес', 'спільні інтереси', 'спільних інтересів']) : '';
  const card = personCard(rec, ctx);
  card.classList.add('person-card-rec');
  card.querySelector('.person-card-head').after(matchMeter(rec.match_percent), common ? h('p', { class: 'muted small' }, common) : '');
  return card;
}

async function renderRecommendations(slot, ctx) {
  loading(slot, 'Підбираємо людей', 2);
  try {
    const page = readPage(await usersApi.recommended(new URLSearchParams({ limit: '6', offset: '0' })));
    doneLoading(slot);
    mount(slot, page.items.length
      ? h('ul', { class: 'person-grid', role: 'list' }, page.items.map((r) => recommendationCard(r, ctx)))
      : emptyState({ iconName: 'sparkles', title: 'Поки нікого підібрати', text: 'Додай інтереси в профілі — ми шукаємо людей зі спільними захопленнями.', action: h('a', { class: 'btn btn-secondary', href: '/profile' }, 'До профілю'), headingLevel: 'h3' }));
  } catch (error) {
    doneLoading(slot);
    mount(slot, errorState(error, () => renderRecommendations(slot, ctx), { headingLevel: 'h3' }));
  }
}

function filtersForm(ctx, onApply) {
  const { lookups } = ctx;
  const q = field({ label: 'Імʼя або опис', name: 'q', type: 'search', optional: true, maxlength: 100, autocomplete: 'off' });
  const ageMin = field({ label: 'Вік від', name: 'age_min', type: 'number', optional: true, min: 0, max: 150, inputmode: 'numeric' });
  const ageMax = field({ label: 'до', name: 'age_max', type: 'number', optional: true, min: 0, max: 150, inputmode: 'numeric' });
  const district = field({ label: 'Район', name: 'district_id', type: 'select', optional: true, options: [{ value: '', label: 'Будь-який' }, ...lookups.districts.map((d) => ({ value: d.id, label: d.name }))] });
  const group = field({ label: 'Розмір групи', name: 'group_size', type: 'number', optional: true, min: 2, max: 100, inputmode: 'numeric' });
  const at = field({ label: 'Вільний(-а) о', name: 'at_time', type: 'time', optional: true });
  const budget = field({ label: 'Бюджет, грн', name: 'budget', type: 'number', optional: true, min: 0, step: '0.01', inputmode: 'decimal' });
  const format = field({ label: 'Формат', name: 'activity_format', type: 'select', optional: true, options: [{ value: '', label: 'Будь-який' }, ...FORMATS] });
  const match = field({ label: 'Збіг інтересів від, %', name: 'min_match', type: 'number', optional: true, min: 1, max: 100, inputmode: 'numeric', hint: '100 × спільні / усі інтереси двох людей.' });
  const more = h('details', { class: 'filters-more' },
    h('summary', {}, icon('sliders-horizontal', 'icon icon-sm'), 'Більше фільтрів'),
    h('div', { class: 'stack' },
      chipGroup({ legend: 'Інтереси', name: 'interest_ids', items: lookups.interests }),
      Array.isArray(lookups.goals) ? chipGroup({ legend: 'Цілі', name: 'goal_ids', items: lookups.goals }) : null,
      chipGroup({ legend: 'Категорії планів', name: 'category_ids', items: lookups.categories }),
      h('p', { class: 'field-hint' }, 'Розмір групи, час, бюджет і формат знаходять лише тих, хто відкрив свої уподобання.'),
      h('div', { class: 'field-row' }, group.el, at.el), h('div', { class: 'field-row' }, budget.el, format.el), match.el));
  const form = h('form', { class: 'stack panel filters', role: 'search', 'aria-label': 'Пошук людей', novalidate: true },
    q.el, h('div', { class: 'field-row' }, h('div', { class: 'field-row' }, ageMin.el, ageMax.el), district.el), more,
    h('div', { class: 'filter-actions' },
      h('button', { type: 'submit', class: 'btn btn-primary' }, icon('search', 'icon icon-sm'), 'Шукати'),
      h('button', { type: 'reset', class: 'btn btn-ghost' }, 'Скинути')));
  const read = () => {
    const el = form.elements;
    return {
      q: el.q.value, age_min: el.age_min.value, age_max: el.age_max.value, district_id: el.district_id.value,
      group_size: el.group_size.value, at_time: el.at_time.value, budget: el.budget.value, activity_format: el.activity_format.value, min_match: el.min_match.value,
      interest_ids: checkedIds(form, 'interest_ids'), goal_ids: checkedIds(form, 'goal_ids'), category_ids: checkedIds(form, 'category_ids'),
    };
  };
  form.addEventListener('submit', (e) => {
    e.preventDefault();
    const f = read();
    const upper = form.elements.age_max;
    if (f.age_min && f.age_max && Number(f.age_min) > Number(f.age_max)) {
      upper.setCustomValidity('Верхня межа має бути не меншою за нижню.');
      upper.reportValidity();
      upper.setCustomValidity('');
      return;
    }
    onApply(f);
  });
  form.addEventListener('reset', () => setTimeout(() => onApply(read())));
  /** Повторення пошуку з історії: заповнює поля збереженими критеріями й шукає. */
  form.fill = (params = {}) => {
    form.reset();
    for (const key of ['q', 'age_min', 'age_max', 'district_id', 'group_size', 'at_time', 'budget', 'activity_format', 'min_match']) {
      if (params[key] != null && form.elements[key]) form.elements[key].value = String(params[key]);
    }
    for (const key of ['interest_ids', 'goal_ids', 'category_ids']) {
      const wanted = new Set((params[key] || []).map(String));
      for (const box of form.querySelectorAll(`input[name="${key}"]`)) box.checked = wanted.has(box.value);
    }
    if (['interest_ids', 'goal_ids', 'category_ids', 'group_size', 'at_time', 'budget', 'activity_format', 'min_match'].some((k) => params[k] != null && params[k] !== '')) {
      form.querySelector('details.filters-more')?.setAttribute('open', '');
    }
    setTimeout(() => onApply(read()));
  };
  return form;
}

async function runSearch(results, status, ctx, filters) {
  loading(results, 'Шукаємо людей', 4);
  status.textContent = 'Шукаємо…';
  const fetchPage = (offset) => usersApi.search(peopleParams(filters, offset));
  try {
    const first = readPage(await fetchPage(0));
    doneLoading(results);
    let shown = first.items.length;
    const list = h('ul', { class: 'person-grid', role: 'list' }, first.items.map((p) => personCard(p, ctx)));
    const more = loadMore({
      fetchPage,
      append(items) { list.append(...items.map((p) => personCard(p, ctx))); shown += items.length; status.textContent = `Показано ${count(shown, PEOPLE)}`; },
    });
    more.setNext(first.next);
    status.textContent = shown ? `${first.next === null ? 'Знайдено' : 'Показано'} ${count(shown, PEOPLE)}` : 'Нікого не знайдено';
    mount(results, shown ? h('div', { class: 'stack' }, list, more.node)
      : emptyState({ iconName: 'users', title: 'За цими фільтрами нікого немає', text: 'Спробуй прибрати частину фільтрів. Люди, які приховали уподобання, за ними не знаходяться.', headingLevel: 'h3' }));
  } catch (error) {
    if (isAborted(error)) return;
    doneLoading(results);
    status.textContent = '';
    mount(results, errorState(error, () => runSearch(results, status, ctx, filters), { headingLevel: 'h3' }));
  }
}

function renderCatalogue(container) {
  const recSlot = h('div', {});
  const searchSlot = h('div', { class: 'stack' });
  const results = h('div', {});
  const status = h('p', { class: 'muted small', role: 'status' });
  container.append(h('section', { class: 'page container', 'aria-labelledby': 'people-title' },
    h('div', { class: 'page-head' },
      h('div', {}, h('h1', { id: 'people-title' }, 'Люди'), h('p', {}, 'Знайди компанію зі спільними інтересами. Заблоковані й приховані профілі сюди не потрапляють.')),
      h('a', { class: 'btn btn-secondary', href: '/friends' }, icon('users', 'icon icon-sm'), 'Мої друзі')),
    h('section', { class: 'stack', 'aria-labelledby': 'rec-title' }, h('h2', { id: 'rec-title', class: 'h3' }, 'Тобі можуть сподобатись'), recSlot),
    h('section', { class: 'stack', 'aria-labelledby': 'search-title' }, h('h2', { id: 'search-title', class: 'h3' }, 'Пошук'), searchSlot, status, results)));

  const ctx = { lookups: null, relations: NO_RELATIONS() };
  const start = () => {
    loading(searchSlot, 'Завантажуємо фільтри', 1);
    Promise.all([loadLookups(), loadRelations().catch(NO_RELATIONS)]).then(([lookups, relations]) => {
      Object.assign(ctx, { lookups, relations });
      doneLoading(searchSlot);
      let form = null;
      const historyPanel = searchHistoryPanel({ kind: 'people', lookups, onApply: (params) => form?.fill(params) });
      const apply = (filters) => {
        runSearch(results, status, ctx, filters);
        announce('Пошук оновлено');
        historyPanel.record(filters); // повтор із історії піднімає запис нагору
      };
      form = filtersForm(ctx, apply);
      mount(searchSlot, form, historyPanel);
      renderRecommendations(recSlot, ctx);
      apply({});
    }).catch((error) => mount(searchSlot, errorState(error, start, { headingLevel: 'h3' })));
  };
  start();
}

function renderPerson(container, id) {
  const root = h('section', { class: 'page container-narrow', 'aria-labelledby': 'person-title' });
  container.append(h('div', { class: 'container-narrow' }, h('a', { class: 'back-link', href: '/people' }, icon('arrow-left', 'icon icon-sm'), 'До людей')), root);
  const load = async () => {
    loading(root, 'Завантажуємо профіль', 1);
    try {
      const [person, lookups, relations] = await Promise.all([usersApi.get(id), loadLookups(), loadRelations().catch(NO_RELATIONS)]);
      doneLoading(root);
      document.title = `${person.name} — LinkUp`;
      const isMe = getState().me?.id === person.id;
      const actions = h('div', {});
      const draw = () => mount(actions, isMe
        ? h('a', { class: 'btn btn-secondary', href: '/profile' }, icon('pencil', 'icon icon-sm'), 'Редагувати профіль')
        : relations.available ? relationActions({ userId: person.id, name: person.name, relations, onChange: draw })
          : h('p', { class: 'muted small' }, 'Не вдалося завантажити стан дружби. Онови сторінку.'));
      draw();
      const interests = Array.isArray(person.interests) ? person.interests.map((x) => (x && typeof x === 'object' ? x.name : x)).filter(Boolean) : [];
      const meta = personMeta(person, lookups);
      mount(root,
        h('div', { class: 'page-head profile-head' },
          avatarEl(person.name, person.avatar_url, 'xl', person.district_id),
          h('div', { class: 'stack-xs' }, h('h1', { id: 'person-title' }, person.name), meta ? h('p', { class: 'muted' }, meta) : null,
            ratingSummary(person) ? h('p', { class: 'rating-badge' }, `★ ${ratingSummary(person)}`) : null)),
        isMe ? h('p', { class: 'alert alert-info' }, 'Так твій профіль бачать інші користувачі.') : null,
        person.bio ? h('section', { class: 'stack', 'aria-labelledby': 'bio-title' }, h('h2', { id: 'bio-title', class: 'h3' }, 'Про себе'), h('p', {}, person.bio)) : null,
        interests.length ? h('section', { class: 'stack', 'aria-labelledby': 'int-title' }, h('h2', { id: 'int-title', class: 'h3' }, 'Інтереси'), h('ul', { class: 'tag-list', role: 'list' }, interests.map((n) => h('li', { class: 'badge' }, n)))) : null,
        galleryFor(person.id),
        actions,
        historySection(person),
        reviewsSection(person),
        isMe ? null : h('div', {}, reportButton({ target_user_id: person.id }, person.name)));
    } catch (error) {
      doneLoading(root);
      mount(root, error?.status === 404
        ? emptyState({ iconName: 'lock', title: 'Профіль недоступний', text: 'Людина приховала профіль, ви заблокували одне одного або акаунта не існує.', action: h('a', { class: 'btn btn-primary', href: '/people' }, 'До людей'), headingLevel: 'h1' })
        : errorState(error, load, { headingLevel: 'h1' }));
    }
  };
  load();
}

export const peoplePage = {
  title: (ctx) => (ctx.query.has('user') ? 'Профіль' : 'Люди'),
  render(container, ctx) {
    if (!getState().me) { signInGate(container, 'Люди поруч', 'Увійди, щоб шукати компанію й додавати друзів.'); return; }
    if (ctx.query.has('user')) {
      const id = positiveInt(ctx.query.get('user'));
      if (!id) { container.append(h('section', { class: 'page container-narrow' }, emptyState({ iconName: 'compass', title: 'Некоректне посилання', text: 'Перевір адресу профілю.', headingLevel: 'h1' }))); return; }
      renderPerson(container, id);
      return;
    }
    renderCatalogue(container);
  },
};
