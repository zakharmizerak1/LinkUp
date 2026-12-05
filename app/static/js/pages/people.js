// Люди (/people): пошук за віком, районом та інтересами, сортування за збігом інтересів.
// Профіль людини (/people/ID): вік (не дата народження), район, інтереси, дружба.
// Email, дата народження й точні місця зустрічей у відповідях сервера відсутні.
import { h, icon, mount } from '../core/dom.js';
import { getState, interestName } from '../core/store.js';
import { updateQuery } from '../core/router.js';
import { formatDate } from '../core/format.js';
import { api, query } from '../api.js';
import { chipGroup, checkedIds } from '../components/form.js';
import { loading, doneLoading, emptyState, errorState } from '../components/states.js';
import { loadMore } from '../components/load-more.js';
import { avatar } from '../components/avatar.js';
import { districtInfo } from '../components/district-line.js';
import { activityHref } from '../components/activity-card.js';
import { toastError } from '../components/toast.js';
import { requireUser } from './gate.js';

/** Відсоток збігу інтересів (Жаккар, рахує представлення v_user_match у БД). */
function matchMeter(percent, shared) {
  const fill = h('span', { class: 'match-fill' });
  fill.style.inlineSize = `${percent}%`; // через CSSOM: CSP забороняє лише атрибут style
  return h('div', { class: 'match' },
    h('span', { class: 'match-label' }, `Збіг інтересів ${percent}% · спільних: ${shared}`),
    h('span', { class: 'match-track', role: 'meter', 'aria-valuemin': '0', 'aria-valuemax': '100', 'aria-valuenow': String(percent), 'aria-label': 'Збіг інтересів' }, fill));
}

const personMeta = (p) => [`${p.age} р.`, districtInfo(p.district_id)?.name].filter(Boolean).join(' · ');
const interestChips = (ids) => h('ul', { class: 'chips', role: 'list' }, ids.map((id) => h('li', { class: 'chip' }, h('span', {}, interestName(id)))));

function personCard(person) {
  const line = districtInfo(person.district_id);
  return h('li', { class: `card person-card${line ? ` line-${line.slug}` : ''}` },
    h('div', { class: 'person-card-head' }, avatar(person, 'lg'),
      h('div', { class: 'stack-xs' },
        h('h2', { class: 'h4' }, h('a', { href: `/people/${person.id}` }, person.name)),
        h('p', { class: 'muted small' }, personMeta(person)))),
    matchMeter(person.match_percent, person.shared_count),
    person.bio ? h('p', { class: 'person-bio' }, person.bio) : null);
}

function renderList(container, ctx) {
  const { districts, interests } = getState();
  const q = ctx.query;
  const results = h('div', {});
  const number = (name, label) => h('div', { class: 'field' }, h('label', { class: 'field-label', for: name }, label),
    h('input', { class: 'input', type: 'number', id: name, name, min: 16, max: 100, inputmode: 'numeric', value: q.get(name) || '' }));
  const form = h('form', { class: 'filters stack', 'aria-label': 'Пошук людей' },
    h('div', { class: 'field-row' },
      number('min_age', 'Вік від'), number('max_age', 'Вік до'),
      h('div', { class: 'field' }, h('label', { class: 'field-label', for: 'district_id' }, 'Район'),
        h('select', { class: 'select', id: 'district_id', name: 'district_id' }, h('option', { value: '' }, 'Усі райони'),
          districts.map((d) => h('option', { value: d.id, selected: String(d.id) === q.get('district_id') }, d.name))))),
    h('details', { class: 'filters-more', open: q.has('interest_id') },
      h('summary', {}, icon('sliders-horizontal', 'icon icon-sm'), 'Інтереси'),
      chipGroup({ legend: 'Хоча б один із інтересів', name: 'interest_id', items: interests, selected: q.getAll('interest_id').map(Number) })),
    h('div', { class: 'filter-actions' }, h('button', { type: 'submit', class: 'btn btn-primary' }, icon('search'), 'Знайти')));

  container.append(h('section', { class: 'page container', 'aria-labelledby': 'people-title' },
    h('div', { class: 'page-head' }, h('div', {}, h('h1', { id: 'people-title' }, 'Люди'),
      h('p', {}, 'Спершу ті, з ким у тебе більше спільних інтересів.'))),
    form, results));

  const readFilters = () => ({
    min_age: form.elements.min_age.value, max_age: form.elements.max_age.value,
    district_id: form.elements.district_id.value, interest_id: checkedIds(form, 'interest_id'),
  });
  const load = async () => {
    const filters = readFilters();
    const fetchPage = (offset) => api(`/users${query({ ...filters, offset, limit: 12 })}`);
    loading(results, 'Шукаємо людей', 3);
    try {
      const page = await fetchPage(0);
      doneLoading(results);
      if (!page.items.length) { mount(results, emptyState({ iconName: 'users', title: 'Нікого не знайдено', text: 'Спробуй змінити вік, район чи інтереси.' })); return; }
      const list = h('ul', { class: 'person-grid', role: 'list' }, page.items.map(personCard));
      let shown = page.items.length;
      const more = loadMore({ fetchPage, append: (items) => { shown += items.length; list.append(...items.map(personCard)); } });
      more.update(page, shown);
      mount(results, h('div', { class: 'stack' }, list, more.node));
    } catch (error) {
      doneLoading(results);
      mount(results, errorState(error, load));
    }
  };
  form.addEventListener('submit', (e) => {
    e.preventDefault();
    updateQuery(new URLSearchParams(query(readFilters()).slice(1)));
    load();
  });
  load();
}

/** Кнопки дружби залежно від стану: none | outgoing | incoming | friends | self. */
function friendActions(person, reload) {
  const button = (label, className, method, path, body) => {
    const el = h('button', { type: 'button', class: className }, label);
    el.addEventListener('click', async () => {
      el.disabled = true;
      try { await api(path, { method, body }); reload(); } catch (error) { toastError(error.message); el.disabled = false; }
    });
    return el;
  };
  const remove = (label, className) => button(label, className, 'DELETE', `/friends/${person.id}`);
  switch (person.friendship) {
    case 'none': return [button('Додати в друзі', 'btn btn-primary', 'POST', '/friends', { user_id: person.id })];
    case 'outgoing': return [h('p', { class: 'muted small' }, 'Запит надіслано.'), remove('Скасувати запит', 'btn btn-secondary')];
    case 'incoming': return [button('Прийняти запит', 'btn btn-primary', 'POST', `/friends/${person.id}/accept`), remove('Відхилити', 'btn btn-secondary')];
    case 'friends': return [h('a', { class: 'btn btn-primary', href: `/messages/${person.id}` }, icon('message-circle'), 'Написати'), remove('Видалити з друзів', 'btn btn-ghost')];
    default: return [h('a', { class: 'btn btn-secondary', href: '/profile' }, 'Редагувати профіль')];
  }
}

function renderPerson(container, id) {
  const root = h('section', { class: 'page container-narrow stack' });
  container.append(root);
  const load = async () => {
    loading(root, 'Завантажуємо профіль', 1);
    try {
      const person = await api(`/users/${id}`);
      doneLoading(root);
      document.title = `${person.name} — LinkUp`;
      mount(root,
        h('a', { class: 'back-link', href: '/people' }, icon('arrow-left', 'icon icon-sm'), 'До людей'),
        h('div', { class: 'page-head profile-head' }, avatar(person, 'xl'),
          h('div', { class: 'stack-xs' }, h('h1', {}, person.name), h('p', { class: 'muted' }, personMeta(person)))),
        person.friendship !== 'self' ? matchMeter(person.match_percent, person.shared_count) : null,
        person.bio ? h('p', {}, person.bio) : null,
        person.interest_ids.length ? h('section', { class: 'stack', 'aria-labelledby': 'interests-title' },
          h('h2', { id: 'interests-title', class: 'h4' }, 'Інтереси'), interestChips(person.interest_ids)) : null,
        h('div', { class: 'action-row' }, friendActions(person, load)),
        h('section', { class: 'stack', 'aria-labelledby': 'plans-title' },
          h('h2', { id: 'plans-title', class: 'h4' }, 'Відкриті плани'),
          person.activities.length
            ? h('ul', { class: 'stack', role: 'list' }, person.activities.map((a) => h('li', {},
              h('a', { href: activityHref(a.id) }, a.title), h('span', { class: 'muted small' }, ` · ${formatDate(a.starts_at)}`))))
            : h('p', { class: 'muted small' }, 'Зараз відкритих планів немає.')));
    } catch (error) {
      doneLoading(root);
      mount(root, errorState(error, load));
    }
  };
  load();
}

export const peoplePage = {
  title: 'Люди',
  render(container, ctx) {
    if (!requireUser(container, 'Люди', 'Шукати людей за інтересами можна після входу.')) return;
    if (ctx.params.id) renderPerson(container, Number(ctx.params.id));
    else renderList(container, ctx);
  },
};
