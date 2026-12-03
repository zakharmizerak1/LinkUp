// Каталог планів. Фільтри зберігаються в URL (?q=&city=&category_id=&from=&to=&spots=1&sort=budget),
// тому посиланням можна поділитися, а «Назад» повертає ті самі результати.
// Деталі плану живуть на /activities/ID; старе /explore?activity=ID перенаправляється туди.
import { h, icon, mount, announce } from '../core/dom.js';
import { getState } from '../core/store.js';
import { activities as activitiesApi, lookups as lookupsApi } from '../api/endpoints.js';
import { isAborted } from '../api/client.js';
import { activityCard, sortAvailableFirst, activityHref } from '../components/activity-card.js';
import { loading, doneLoading, emptyState, errorState } from '../components/states.js';
import { createPlanButton } from '../components/activity-form.js';
import { count, kyivDayBoundsUtc } from '../core/format.js';
import { getCategoryPrefs } from '../core/session.js';
import { updateQuery, navigate } from '../core/router.js';
import { positiveInt } from '../core/url.js';
import { renderActivity } from './activity.js';
import { loadMore } from '../components/load-more.js';
import { pageParams, readPage } from '../api/pagination.js';
import { nearbyParams, formatDistance, LVIV_CENTER, RADIUS_STEPS } from '../core/social-model.js';
import { schematicMap } from '../components/activity-map.js';
import { interactiveMap } from '../components/leaflet-map.js';
import { searchHistoryPanel } from '../components/search-history.js';

// Leaflet із резервною SVG-схемою (без тайлів, офлайн, помилка завантаження).
const activityMap = (options) => interactiveMap({ ...options, fallback: () => schematicMap(options) });

/** Центр для карти — з тим самим округленням, що й у запиті (~100 м), щоб точна позиція не потрапляла в DOM. */
const roundedCenter = (c) => ({ lat: Number(c.lat.toFixed(3)), lon: Number(c.lon.toFixed(3)) });
import { formatDate, formatTime } from '../core/format.js';

/**
 * «Поруч зі мною»: радіусний пошук (GET /api/activities?sort=distance&lat&lon&radius_km) зі схематичною картою.
 * Геолокація запитується лише після натискання кнопки (Permissions-Policy: geolocation=(self)); ручне введення
 * координат лишається. Центр округлюється до ~100 м і не пишеться в URL; сервер прибирає його з журналу доступу.
 */
function nearbyPanel({ results, status, onExit, onSearch }) {
  let center = null;
  const centerText = h('p', { class: 'muted small', role: 'status' }, 'Центр пошуку не обрано.');
  const setCenter = (lat, lon, label) => { center = { lat, lon }; centerText.textContent = `Центр: ${label}.`; };
  const locate = h('button', { type: 'button', class: 'btn btn-secondary btn-sm' }, icon('locate-fixed', 'icon icon-sm'), 'Моє розташування');
  const cityCenter = h('button', { type: 'button', class: 'btn btn-ghost btn-sm' }, icon('map-pin', 'icon icon-sm'), 'Центр Львова');
  const lat = h('input', { class: 'input', type: 'number', id: 'near-lat', name: 'lat', step: '0.001', min: '-90', max: '90', inputmode: 'decimal' });
  const lon = h('input', { class: 'input', type: 'number', id: 'near-lon', name: 'lon', step: '0.001', min: '-180', max: '180', inputmode: 'decimal' });
  const radius = h('select', { class: 'select', id: 'near-radius', name: 'radius_km' }, RADIUS_STEPS.map((km) => h('option', { value: km, selected: km === 3 }, `${km} км`)));
  const manual = h('details', { class: 'filters-more' }, h('summary', {}, 'Ввести координати вручну'),
    h('div', { class: 'field-row' },
      h('div', { class: 'field' }, h('label', { class: 'field-label', for: 'near-lat' }, 'Широта'), lat),
      h('div', { class: 'field' }, h('label', { class: 'field-label', for: 'near-lon' }, 'Довгота'), lon)));
  const go = h('button', { type: 'submit', class: 'btn btn-primary' }, icon('search', 'icon icon-sm'), 'Показати поруч');
  const form = h('form', { class: 'stack', novalidate: true },
    h('p', { class: 'muted small' }, 'Покажемо плани з точним місцем, яке тобі доступне, від найближчих. Координати округлюємо приблизно до 100 м і не зберігаємо в адресі сторінки.'),
    h('div', { class: 'action-row' }, locate, cityCenter), centerText, manual,
    h('div', { class: 'field' }, h('label', { class: 'field-label', for: 'near-radius' }, 'Радіус'), radius), go);
  const panel = h('details', { class: 'filters-more nearby' }, h('summary', {}, icon('map-pin', 'icon icon-sm'), 'Поруч зі мною'), form);

  cityCenter.addEventListener('click', () => setCenter(LVIV_CENTER.lat, LVIV_CENTER.lon, 'центр Львова'));
  locate.addEventListener('click', () => {
    if (!('geolocation' in navigator)) { centerText.textContent = 'Браузер не визначає розташування. Обери центр Львова або введи координати.'; return; }
    locate.disabled = true;
    centerText.textContent = 'Визначаємо розташування…';
    navigator.geolocation.getCurrentPosition(
      (pos) => { locate.disabled = false; setCenter(pos.coords.latitude, pos.coords.longitude, 'твоє розташування (приблизно)'); },
      (err) => {
        locate.disabled = false;
        centerText.textContent = err.code === 1
          ? 'Доступ до розташування заборонено. Обери центр Львова або введи координати.'
          : 'Не вдалося визначити розташування. Спробуй ще раз або введи координати.';
      },
      { enableHighAccuracy: false, maximumAge: 600000, timeout: 10000 });
  });

  const row = (a) => h('li', { class: 'card nearby-item' },
    h('div', { class: 'stack-xs' }, h('h2', { class: 'h4' }, h('a', { href: activityHref(a.id) }, a.title)),
      h('p', { class: 'muted small' }, `${formatDate(a.starts_at)}, ${formatTime(a.starts_at)}`)),
    h('span', { class: 'badge badge-primary', title: a.distance_approximate ? 'Відстань до центру району плану' : null },
      `${a.distance_approximate ? '≈ ' : ''}${formatDistance(a.distance_km)}`));

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (lat.value !== '' || lon.value !== '') setCenter(Number(lat.value), Number(lon.value), 'введені координати');
    const km = radius.value;
    if (!center || !nearbyParams({ ...center, radius_km: km })) { centerText.textContent = 'Обери центр: своє розташування, центр Львова або коректні координати.'; return; }
    const fetchPage = (offset) => activitiesApi.list(nearbyParams({ ...center, radius_km: km }, offset), 'explore');
    onSearch?.(km); // в історію йде лише радіус, без центру
    const back = h('button', { type: 'button', class: 'btn btn-ghost btn-sm', on: { click: onExit } }, 'Повернутися до каталогу');
    loading(results, 'Шукаємо поруч', 3);
    status.textContent = 'Шукаємо поруч…';
    try {
      // Сервер повертає лише плани з доступною цьому користувачеві точною точкою й додає `distance_km`.
      const first = readPage(await fetchPage(0));
      doneLoading(results);
      const shown = [...first.items];
      const mapSlot = h('div', {});
      const drawMap = () => mount(mapSlot, activityMap({ items: shown, center: roundedCenter(center), radiusKm: Number(km), title: `Плани в радіусі ${km} км` }));
      drawMap();
      const list = h('ul', { class: 'nearby-list', role: 'list' }, first.items.map(row));
      const more = loadMore({ fetchPage, append: (items) => { shown.push(...items); list.append(...items.map(row)); drawMap(); } });
      more.setNext(first.next);
      status.textContent = first.items.length ? `Плани в радіусі ${km} км` : '';
      mount(results, first.items.length ? h('div', { class: 'stack' }, back, mapSlot, list, more.node)
        : h('div', { class: 'stack' }, emptyState({ iconName: 'map-pin', title: `У радіусі ${km} км планів немає`, text: 'Сторонні плани шукаються за центром їхнього району, власні й підтверджені — за точною точкою. Збільш радіус або подивись увесь каталог.' }), back));
    } catch (error) {
      if (isAborted(error)) return;
      doneLoading(results);
      status.textContent = '';
      mount(results, h('div', { class: 'stack' }, errorState(error), back));
    }
  });
  return panel;
}

const QUERY_MAX = 100;

function toApiParams(query) {
  const params = new URLSearchParams();
  const q = (query.get('q') || '').trim().slice(0, QUERY_MAX);
  const city = (query.get('city') || '').trim().slice(0, QUERY_MAX);
  const category = positiveInt(query.get('category_id') || '');
  if (q) params.set('q', q);
  if (city) params.set('city', city);
  if (category) params.set('category_id', String(category));
  const from = kyivDayBoundsUtc(query.get('from') || '');
  const to = kyivDayBoundsUtc(query.get('to') || '');
  if (from) params.set('from_date', from.from);
  if (to) params.set('to_date', to.to);
  if (query.get('spots') === '1') params.set('spots', 'true');
  if (query.get('sort') === 'budget') params.set('sort', 'budget');
  const district = positiveInt(query.get('district_id') || '');
  if (district) params.set('district_id', String(district));
  const budget = Number(query.get('max_budget'));
  if (query.get('max_budget') && Number.isFinite(budget) && budget >= 0 && budget < 1e10) params.set('max_budget', String(Math.round(budget * 100) / 100));
  return params;
}

function renderList(container, query) {
  const { categories } = getState();
  const results = h('div', { id: 'results' });
  const status = h('p', { class: 'results-status', role: 'status', 'aria-live': 'polite' });

  const searchInput = h('input', { class: 'input', type: 'search', id: 'q', name: 'q', maxlength: QUERY_MAX, value: query.get('q') || '', placeholder: 'Кіно, біг, район, місто…', autocomplete: 'off', enterkeyhint: 'search' });
  const cityInput = h('input', { class: 'input', id: 'city', name: 'city', maxlength: QUERY_MAX, value: query.get('city') || '', placeholder: 'Будь-яке місто', autocomplete: 'address-level2' });
  const categorySelect = h('select', { class: 'select', id: 'category_id', name: 'category_id' },
    h('option', { value: '' }, 'Усі категорії'),
    categories.map((c) => h('option', { value: c.id, selected: String(c.id) === query.get('category_id') }, c.name)));
  const fromInput = h('input', { class: 'input', type: 'date', id: 'from', name: 'from', value: query.get('from') || '' });
  const toInput = h('input', { class: 'input', type: 'date', id: 'to', name: 'to', value: query.get('to') || '' });
  const spots = h('input', { type: 'checkbox', id: 'spots', name: 'spots', value: '1', checked: query.get('spots') === '1' });
  // FR-019: «місце» — публічний район (точна адреса плану приватна, ADR-008).
  const districtSelect = h('select', { class: 'select', id: 'district_id', name: 'district_id' }, h('option', { value: '' }, 'Будь-який район'));
  lookupsApi.districts().then((list) => {
    districtSelect.append(...(list || []).map((d) => h('option', { value: d.id, selected: String(d.id) === query.get('district_id') }, d.name)));
  }).catch(() => {});
  const budgetInput = h('input', { class: 'input', type: 'number', id: 'max_budget', name: 'max_budget', min: 0, step: 1, inputmode: 'numeric', value: query.get('max_budget') || '', placeholder: 'Без обмеження' });
  const advancedOpen = Boolean(query.get('from') || query.get('to') || query.get('spots') || query.get('sort') || query.get('district_id') || query.get('max_budget'));

  // Поля «Місто» та «Категорія»: на desktop — в основному ряду, на мобільному — у розкривній панелі «Фільтри».
  const cityField = h('div', { class: 'field' }, h('label', { class: 'field-label', for: 'city' }, 'Місто'), cityInput);
  const categoryField = h('div', { class: 'field' }, h('label', { class: 'field-label', for: 'category_id' }, 'Категорія'), categorySelect);
  const submit = h('button', { type: 'submit', class: 'btn btn-primary filters-submit', 'aria-label': 'Знайти' }, icon('search'), h('span', { class: 'filters-submit-label' }, 'Знайти'));
  const main = h('div', { class: 'filters-main' },
    h('div', { class: 'field field-search' }, h('label', { class: 'field-label', for: 'q' }, 'Що шукаєш'),
      h('div', { class: 'input-icon' }, icon('search', 'icon'), searchInput)),
    submit);
  const advanced = h('div', { class: 'filters-advanced' },
    h('div', { class: 'field' }, h('label', { class: 'field-label', for: 'from' }, 'Від дати'), fromInput),
    h('div', { class: 'field' }, h('label', { class: 'field-label', for: 'to' }, 'До дати'), toInput),
    h('div', { class: 'field' }, h('label', { class: 'field-label', for: 'district_id' }, 'Район'), districtSelect),
    h('div', { class: 'field' }, h('label', { class: 'field-label', for: 'max_budget' }, 'Бюджет до, грн'), budgetInput),
    h('label', { class: 'checkbox', for: 'spots' }, spots, 'Лише з вільними місцями'),
    h('div', { class: 'field' }, h('label', { class: 'field-label', for: 'sort' }, 'Сортування'),
      h('select', { class: 'select', id: 'sort', name: 'sort' }, h('option', { value: '', selected: query.get('sort') !== 'budget' }, 'Спершу найближчі'), h('option', { value: 'budget', selected: query.get('sort') === 'budget' }, 'Спершу дешевші'))));
  const summaryLabel = h('span', {}, 'Фільтри');
  const details = h('details', { class: 'filters-more', open: advancedOpen },
    h('summary', {}, icon('sliders-horizontal', 'icon icon-sm'), summaryLabel), advanced);
  const form = h('form', { class: 'filters', role: 'search', 'aria-label': 'Пошук планів' }, main, details);

  const wide = matchMedia('(min-width: 768px)');
  const placeFields = () => {
    if (wide.matches) { main.insertBefore(cityField, submit); main.insertBefore(categoryField, submit); }
    else advanced.prepend(cityField, categoryField);
  };
  const updateSummary = () => {
    const active = [cityInput.value.trim(), categorySelect.value, fromInput.value, toInput.value, spots.checked ? '1' : '', districtSelect.value, budgetInput.value]
      .slice(wide.matches ? 2 : 0).filter(Boolean).length;
    summaryLabel.textContent = wide.matches ? (active ? `Більше фільтрів (${active})` : 'Більше фільтрів') : (active ? `Фільтри (${active})` : 'Фільтри');
  };
  placeFields();
  updateSummary();
  wide.addEventListener('change', () => { placeFields(); updateSummary(); });

  const reset = h('button', { type: 'button', class: 'btn btn-ghost btn-sm' }, 'Скинути фільтри');
  // FR-022: повторення пошуку з історії — заповнюємо поля й шукаємо знову.
  const historyPanel = getState().me ? searchHistoryPanel({ kind: 'activities', onApply: (params) => {
    form.reset();
    searchInput.value = params.q || ''; cityInput.value = params.city || '';
    categorySelect.value = params.category_id ? String(params.category_id) : '';
    fromInput.value = params.from || ''; toInput.value = params.to || '';
    spots.checked = params.spots === '1'; form.elements.sort.value = params.sort || '';
    districtSelect.value = params.district_id ? String(params.district_id) : '';
    budgetInput.value = params.max_budget ?? '';
    details.open = Boolean(params.from || params.to || params.spots || params.sort || params.district_id || params.max_budget);
    apply({ immediate: true });
    if (params.radius_km) { // центр не зберігається: відкриваємо «Поруч зі мною» з тим самим радіусом
      const near = document.getElementById('near-radius');
      if (near) { near.value = String(params.radius_km); near.closest('details').open = true; near.focus(); }
    }
  } }) : null;

  container.append(h('section', { class: 'page container', 'aria-labelledby': 'explore-title' },
    h('div', { class: 'page-head' },
      h('div', {}, h('h1', { id: 'explore-title' }, 'Плани у Львові'),
        h('p', {}, 'Обирай за настроєм, датою чи категорією. Повні плани стоять наприкінці списку.')),
      getState().me ? createPlanButton((a) => navigate(activityHref(a.id)), { className: 'btn btn-primary page-create' }) : null),
    form,
    nearbyPanel({ results, status, onExit: () => load(readForm()), onSearch: (km) => historyPanel?.record({ radius_km: km }) }),
    historyPanel,
    h('div', { class: 'results-bar' }, status, reset),
    results));

  let timer = null;
  const readForm = () => {
    const params = new URLSearchParams();
    for (const [key, value] of new FormData(form)) if (String(value).trim()) params.set(key, String(value).trim());
    return params;
  };
  const load = async (params) => {
    loading(results, 'Шукаємо плани', 6);
    status.textContent = 'Шукаємо…';
    try {
      // Серверна пагінація: перша сторінка тут, наступні — кнопкою «Показати ще».
      const apiParams = toApiParams(params);
      const fetchPage = (offset) => activitiesApi.list(pageParams(apiParams, offset), 'explore');
      const prefs = getCategoryPrefs();
      const first = readPage(await fetchPage(0));
      const items = sortAvailableFirst(first.items, prefs);
      doneLoading(results);
      let shown = items.length;
      const describe = (more) => (shown ? `${more ? 'Показано' : 'Знайдено'} ${count(shown, ['план', 'плани', 'планів'])}` : 'Нічого не знайдено');
      status.textContent = describe(first.next !== null);
      const grid = h('div', { class: 'card-grid' }, items.map((a) => activityCard(a, { headingLevel: 'h2' })));
      const more = loadMore({
        fetchPage,
        append(list) {
          grid.append(...sortAvailableFirst(list, prefs).map((a) => activityCard(a, { headingLevel: 'h2' })));
          loaded.push(...list);
          if (mapButton.getAttribute('aria-pressed') === 'true') mount(view, activityMap({ items: loaded, title: 'Плани на карті' }));
          shown += list.length;
          queueMicrotask(() => { status.textContent = describe(!more.node.hidden); });
        },
      });
      more.setNext(first.next);
      // «Список / Карта»: карта будується з уже завантажених планів; точки — лише з доступними координатами.
      const loaded = [...items];
      const view = h('div', {}, grid);
      const mapButton = h('button', { type: 'button', class: 'btn btn-ghost btn-sm', 'aria-pressed': 'false' }, icon('map-pin', 'icon icon-sm'), 'Карта');
      mapButton.addEventListener('click', () => {
        const onMap = mapButton.getAttribute('aria-pressed') !== 'true';
        mapButton.setAttribute('aria-pressed', String(onMap));
        mapButton.lastChild.textContent = onMap ? 'Список' : 'Карта';
        mount(view, onMap ? activityMap({ items: loaded, title: 'Плани на карті' }) : grid);
      });
      mount(results, items.length
        ? h('div', { class: 'stack' }, h('div', { class: 'view-toggle' }, mapButton), view, more.node)
        : emptyState({
          iconName: 'search', title: 'За цими фільтрами планів немає', text: 'Спробуй інші дати чи категорію або запропонуй власний план.',
          action: h('div', { class: 'empty-actions' }, h('button', { type: 'button', class: 'btn btn-secondary', on: { click: () => reset.click() } }, 'Скинути фільтри'),
            getState().me ? createPlanButton((a) => navigate(activityHref(a.id))) : h('a', { class: 'btn btn-primary', href: '/welcome' }, 'Створити акаунт')),
        }));
    } catch (error) {
      if (isAborted(error)) return; // новіший запит уже в дорозі
      doneLoading(results);
      status.textContent = '';
      mount(results, errorState(error, () => load(params)));
    }
  };
  // Запис в історію — лише після того, як пошук «устоявся» (не кожна набрана літера).
  let recordTimer = null;
  const apply = ({ immediate = false } = {}) => {
    const params = readForm(); updateQuery(params); updateSummary(); load(params);
    clearTimeout(recordTimer);
    recordTimer = setTimeout(() => historyPanel?.record(Object.fromEntries(params)), immediate ? 0 : 1500);
  };

  form.addEventListener('submit', (e) => { e.preventDefault(); clearTimeout(timer); apply({ immediate: true }); announce('Результати оновлено'); });
  form.addEventListener('input', (e) => { if (e.target.matches('input[type=search], #city, #max_budget')) { clearTimeout(timer); timer = setTimeout(apply, 300); } });
  form.addEventListener('change', (e) => { if (e.target.matches('select, input[type=date], input[type=checkbox]')) apply(); });
  reset.addEventListener('click', () => { form.reset(); for (const el of form.elements) if ('value' in el && el.type !== 'checkbox' && el.type !== 'submit') el.value = ''; spots.checked = false; apply(); searchInput.focus(); });
  const onSaved = () => load(readForm());
  window.addEventListener('linkup:activity-saved', onSaved);

  load(query);
  return () => { clearTimeout(timer); clearTimeout(recordTimer); window.removeEventListener('linkup:activity-saved', onSaved); wide.removeEventListener('change', placeFields); };
}

export const explorePage = {
  title: (ctx) => (ctx.query.get('activity') ? 'План' : 'Плани'),
  render(container, ctx) {
    // Старі посилання /explore?activity=ID ведуть на канонічну адресу /activities/ID.
    if (ctx.query.has('activity')) {
      const id = positiveInt(ctx.query.get('activity') || '');
      if (id) { navigate(activityHref(id), { replace: true }); return undefined; }
      return renderActivity(container, id);
    }
    return renderList(container, ctx.query);
  },
};
