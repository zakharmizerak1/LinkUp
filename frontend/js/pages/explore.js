// Каталог планів. Фільтри живуть в URL (?q=&category_id=&district_id=&date_from=&date_to=),
// тому посиланням можна поділитися, а «Назад» повертає ті самі результати.
import { h, icon, mount, announce } from '../core/dom.js';
import { getState } from '../core/store.js';
import { navigate, updateQuery } from '../core/router.js';
import { count } from '../core/format.js';
import { api, query } from '../api.js';
import { activityCard, activityHref } from '../components/activity-card.js';
import { loading, doneLoading, emptyState, errorState } from '../components/states.js';
import { createButton } from '../components/activity-form.js';
import { loadMore } from '../components/load-more.js';
import { activitiesMap } from '../components/map.js';

const FILTERS = ['q', 'category_id', 'district_id', 'date_from', 'date_to'];

function selectField(id, label, list, emptyLabel, value) {
  return h('div', { class: 'field' }, h('label', { class: 'field-label', for: id }, label),
    h('select', { class: 'select', id, name: id },
      h('option', { value: '' }, emptyLabel),
      list.map((x) => h('option', { value: x.id, selected: String(x.id) === value }, x.name))));
}

function dateField(id, label, value) {
  return h('div', { class: 'field' }, h('label', { class: 'field-label', for: id }, label),
    h('input', { class: 'input', type: 'date', id, name: id, value: value || '' }));
}

export const explorePage = {
  title: 'Плани',
  render(container, ctx) {
    const { categories, districts, me } = getState();
    const initial = (name) => ctx.query.get(name) || '';
    const results = h('div', { id: 'results' });
    const status = h('p', { class: 'results-status', role: 'status', 'aria-live': 'polite' });
    const search = h('input', { class: 'input', type: 'search', id: 'q', name: 'q', maxlength: 100, value: initial('q'), placeholder: 'Кіно, біг, настолки…', autocomplete: 'off', enterkeyhint: 'search' });

    const form = h('form', { class: 'filters', role: 'search', 'aria-label': 'Пошук планів' },
      h('div', { class: 'filters-main' },
        h('div', { class: 'field field-search' }, h('label', { class: 'field-label', for: 'q' }, 'Що шукаєш'),
          h('div', { class: 'input-icon' }, icon('search', 'icon'), search)),
        h('button', { type: 'submit', class: 'btn btn-primary filters-submit', 'aria-label': 'Знайти' }, icon('search'), h('span', { class: 'filters-submit-label' }, 'Знайти'))),
      h('details', { class: 'filters-more', open: FILTERS.slice(1).some(initial) },
        h('summary', {}, icon('sliders-horizontal', 'icon icon-sm'), 'Фільтри'),
        h('div', { class: 'filters-advanced' },
          selectField('category_id', 'Категорія', categories, 'Усі категорії', initial('category_id')),
          selectField('district_id', 'Район', districts, 'Усі райони', initial('district_id')),
          dateField('date_from', 'Від дати', initial('date_from')),
          dateField('date_to', 'До дати', initial('date_to')))));

    const reset = h('button', { type: 'button', class: 'btn btn-ghost btn-sm' }, 'Скинути фільтри');
    container.append(h('section', { class: 'page container', 'aria-labelledby': 'explore-title' },
      h('div', { class: 'page-head' },
        h('div', {}, h('h1', { id: 'explore-title' }, 'Плани у Львові'),
          h('p', {}, 'Обирай за назвою, категорією, районом чи датою.')),
        me ? createButton((saved) => navigate(activityHref(saved.id)), { className: 'btn btn-primary page-create' }) : null),
      form,
      h('div', { class: 'results-bar' }, status, reset),
      results));

    const readFilters = () => Object.fromEntries(FILTERS.map((name) => [name, String(form.elements[name].value).trim()]));
    let requestId = 0;

    async function load() {
      const filters = readFilters();
      const id = ++requestId;
      const fetchPage = (offset) => api(`/activities${query({ ...filters, offset, limit: 12 })}`);
      loading(results, 'Шукаємо плани', 6);
      status.textContent = 'Шукаємо…';
      try {
        const page = await fetchPage(0);
        if (id !== requestId) return; // поки чекали, користувач змінив фільтри
        doneLoading(results);
        const loaded = [...page.items];
        const describe = () => { status.textContent = loaded.length ? `Показано ${count(loaded.length, ['план', 'плани', 'планів'])}` : 'Нічого не знайдено'; };
        describe();
        if (!loaded.length) {
          mount(results, emptyState({
            iconName: 'search', title: 'За цими фільтрами планів немає', text: 'Спробуй інші дати чи категорію або запропонуй власний план.',
            action: h('button', { type: 'button', class: 'btn btn-secondary', on: { click: () => reset.click() } }, 'Скинути фільтри'),
          }));
          return;
        }
        const grid = h('div', { class: 'card-grid' }, loaded.map((a) => activityCard(a, { headingLevel: 'h2' })));
        const view = h('div', {}, grid);
        const mapButton = h('button', { type: 'button', class: 'btn btn-ghost btn-sm', 'aria-pressed': 'false' }, icon('map-pin', 'icon icon-sm'), h('span', {}, 'Карта'));
        const onMap = () => mapButton.getAttribute('aria-pressed') === 'true';
        mapButton.addEventListener('click', () => {
          mapButton.setAttribute('aria-pressed', String(!onMap()));
          mapButton.lastChild.textContent = onMap() ? 'Список' : 'Карта';
          mount(view, onMap() ? activitiesMap(loaded) : grid);
        });
        const more = loadMore({
          fetchPage,
          append(items) {
            loaded.push(...items);
            grid.append(...items.map((a) => activityCard(a, { headingLevel: 'h2' })));
            if (onMap()) mount(view, activitiesMap(loaded));
            describe();
          },
        });
        more.update(page, loaded.length);
        mount(results, h('div', { class: 'stack' }, h('div', { class: 'view-toggle' }, mapButton), view, more.node));
      } catch (error) {
        if (id !== requestId) return;
        doneLoading(results);
        status.textContent = '';
        mount(results, errorState(error, load));
      }
    }

    const apply = () => {
      const params = new URLSearchParams(Object.entries(readFilters()).filter(([, v]) => v));
      updateQuery(params);
      load();
    };
    let timer = null;
    form.addEventListener('submit', (e) => { e.preventDefault(); clearTimeout(timer); apply(); announce('Результати оновлено'); });
    form.addEventListener('change', (e) => { if (e.target.matches('select, input[type=date]')) apply(); });
    search.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(apply, 300); });
    reset.addEventListener('click', () => { for (const name of FILTERS) form.elements[name].value = ''; apply(); search.focus(); });

    load();
    return () => clearTimeout(timer);
  },
};
