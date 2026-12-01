// Секції анкети й профілю. Одна й та сама розмітка використовується в семикроковій анкеті (/welcome)
// і в редагуванні профілю (/profile), тож відповіді редагуються в тому ж вигляді, у якому їх вводили.
// Кожна секція: build(model, lookups) → { el, read() }; read() переносить значення полів у model.
import { h } from '../core/dom.js';
import { field, chipGroup } from './form.js';
import { unavailableState } from './states.js';
import { GENDERS, FORMATS, VISIBILITY, isoDate } from '../core/social-model.js';

const val = (el) => (el.value === '' ? null : el.value);
const checked = (root, name) => [...root.querySelectorAll(`input[name="${name}"]:checked`)].map((i) => Number(i.value)).filter(Number.isInteger);
const withNone = (options, label = 'Не вказувати') => [{ value: '', label }, ...options];

function about(model) {
  const name = field({ label: 'Імʼя', name: 'name', required: true, minlength: 2, maxlength: 80, autocomplete: 'given-name', value: model.name });
  const birth = field({ label: 'Дата народження', name: 'birth_date', type: 'date', required: true, max: isoDate(new Date()), value: model.birth_date || '', hint: 'Інші бачать лише вік у повних роках і лише якщо ти це дозволиш.' });
  const gender = field({ label: 'Стать', name: 'gender', type: 'select', optional: true, options: withNone(GENDERS), value: model.gender || '' });
  const el = h('div', { class: 'stack' }, name.el, h('div', { class: 'field-row' }, birth.el, gender.el));
  return { el, read() { model.name = name.input.value.trim(); model.birth_date = val(birth.input); model.gender = val(gender.input); } };
}

function goals(model, { goals: list }) {
  if (!Array.isArray(list)) {
    // GET /api/goals ще не підключено: не вигадуємо довідник.
    return { el: unavailableState({ title: 'Цілі зʼявляться незабаром', text: 'Список цілей ще підключається на сервері. Цей крок можна пропустити й заповнити пізніше в профілі.', headingLevel: 'h3' }), read() {} };
  }
  const el = chipGroup({ legend: 'Що шукаєш у LinkUp', name: 'goal_ids', items: list, selected: model.goal_ids, hint: 'Можна обрати кілька.' });
  return { el, read() { model.goal_ids = checked(el, 'goal_ids'); } };
}

function interests(model, { interests: list = [], categories = [] }) {
  const el = h('div', { class: 'stack' },
    chipGroup({ legend: 'Твої інтереси', name: 'interest_ids', items: list, selected: model.interest_ids, hint: 'За ними ми підбираємо людей зі спільними захопленнями.' }),
    chipGroup({ legend: 'Які плани цікаві', name: 'preferred_category_ids', items: categories, selected: model.preferred_category_ids }));
  return { el, read() { model.interest_ids = checked(el, 'interest_ids'); model.preferred_category_ids = checked(el, 'preferred_category_ids'); } };
}

function company(model) {
  const p = model.preferences;
  const num = (label, name, min, max) => field({ label, name, type: 'number', optional: true, min, max, step: 1, inputmode: 'numeric', value: p[name] ?? '' });
  const fields = [num('Вік компанії від', 'age_min', 0, 150), num('до', 'age_max', 0, 150), num('Група від', 'group_min', 2, 100), num('до', 'group_max', 2, 100)];
  const el = h('div', { class: 'stack' },
    h('fieldset', { class: 'field' }, h('legend', { class: 'field-label' }, 'Вік людей у компанії'), h('div', { class: 'field-row' }, fields[0].el, fields[1].el)),
    h('fieldset', { class: 'field' }, h('legend', { class: 'field-label' }, 'Розмір групи, включно з тобою'), h('div', { class: 'field-row' }, fields[2].el, fields[3].el)));
  return { el, read() { for (const f of fields) p[f.input.name] = val(f.input); } };
}

function schedule(model, { districts = [] }) {
  const p = model.preferences;
  const from = field({ label: 'Зручний час від', name: 'time_from', type: 'time', optional: true, value: p.time_from?.slice(0, 5) || '' });
  const to = field({ label: 'до', name: 'time_to', type: 'time', optional: true, value: p.time_to?.slice(0, 5) || '', hint: 'Можна через північ, наприклад 22:00–02:00.' });
  const budget = field({ label: 'Бюджет до, грн', name: 'budget_max', type: 'number', optional: true, min: 0, step: '0.01', inputmode: 'decimal', value: p.budget_max ?? '' });
  const format = field({ label: 'Формат', name: 'activity_format', type: 'select', optional: true, options: withNone(FORMATS, 'Будь-який'), value: p.activity_format || '' });
  const district = field({ label: 'Район Львова', name: 'district_id', type: 'select', optional: true, options: withNone(districts.map((d) => ({ value: d.id, label: d.name })), 'Будь-який'), value: p.district_id ?? '' });
  const el = h('div', { class: 'stack' }, h('div', { class: 'field-row' }, from.el, to.el), h('div', { class: 'field-row' }, budget.el, format.el), district.el);
  return {
    el,
    read() {
      p.time_from = val(from.input); p.time_to = val(to.input); p.budget_max = val(budget.input);
      p.activity_format = val(format.input); p.district_id = district.input.value ? Number(district.input.value) : null;
    },
  };
}

function profile(model) {
  const bio = field({ label: 'Про себе', name: 'bio', type: 'textarea', optional: true, maxlength: 1000, rows: 4, value: model.bio, hint: 'Кілька слів про те, що любиш робити. Не пиши тут телефон, адресу чи email.' });
  const city = field({ label: 'Місто', name: 'city', optional: true, maxlength: 100, autocomplete: 'address-level2', value: model.city });
  const photo = h('div', { class: 'field' }, h('p', { class: 'field-label' }, 'Фото профілю'),
    h('p', { class: 'muted small' }, 'Завантаження фото зʼявиться разом із захищеним сховищем зображень. Поки що тебе впізнають за імʼям та ініціалами.'));
  const el = h('div', { class: 'stack' }, bio.el, city.el, photo);
  return { el, read() { model.bio = bio.input.value.trim(); model.city = city.input.value.trim(); } };
}

function privacy(model) {
  const boxes = VISIBILITY.map((v) => {
    const input = h('input', { type: 'checkbox', name: v.key, checked: Boolean(model.visibility[v.key]) });
    return { key: v.key, input, el: h('label', { class: 'check-row' }, input, h('span', {}, h('span', { class: 'check-title' }, v.label), v.hint ? h('span', { class: 'muted small' }, v.hint) : null)) };
  });
  const el = h('fieldset', { class: 'field privacy-list' },
    h('legend', { class: 'field-label' }, 'Що бачать інші користувачі'),
    h('p', { class: 'field-hint' }, 'Імʼя та опис бачать усі, хто може бачити твій профіль. Email, дату народження й точні уподобання ми не показуємо. Заблоковані люди не бачать тебе зовсім.'),
    boxes.map((b) => b.el));
  return { el, read() { for (const b of boxes) model.visibility[b.key] = b.input.checked; } };
}

export const SECTIONS = { about, goals, interests, company, schedule, profile, privacy };

/** Будує кілька секцій поспіль і повертає спільне read(). */
export function buildSections(names, model, lookups) {
  const built = names.map((n) => SECTIONS[n](model, lookups));
  return { nodes: built.map((b) => b.el), read() { for (const b of built) b.read(); } };
}
