// Діалог створення й редагування плану. Час вводиться за Києвом і надсилається в UTC (SEC-017).
import { locationPicker } from './leaflet-map.js';
import { h, icon } from '../core/dom.js';
import { getState } from '../core/store.js';
import { activities, lookups } from '../api/endpoints.js';
import { openDialog } from './dialog.js';
import { field, validate, showServerError, formError, submitButton, withBusy, clearErrors } from './form.js';
import { kyivLocalToUtcIso, toKyivInputValue, kyivParts } from '../core/format.js';
import { toast } from './toast.js';

/** Видимість плану (`ActivityIn.visibility`: public | private). */
function visibilityField(current) {
  const option = (value, label, hint) => h('label', { class: 'check-row' },
    h('input', { type: 'radio', name: 'visibility', value, checked: (current || 'public') === value }),
    h('span', {}, h('span', { class: 'check-title' }, label), h('span', { class: 'muted small' }, hint)));
  return h('fieldset', { class: 'field' },
    h('legend', { class: 'field-label' }, 'Хто бачить план'),
    option('public', 'Усі', 'План зʼявиться в каталозі.'),
    option('private', 'Лише запрошені', 'Бачать запрошені друзі, учасники та ти. Запросити можна на сторінці плану.'));
}

/**
 * Необовʼязкова точка зустрічі для карти й пошуку поруч. Її бачать лише організатор і підтверджені учасники.
 * Геолокація — тільки за натисканням кнопки; координати можна ввести вручну.
 */
function pointField(activity) {
  const lat = field({ label: 'Широта', name: 'latitude', type: 'number', optional: true, min: -90, max: 90, step: 'any', inputmode: 'decimal', value: activity?.latitude ?? '' });
  const lon = field({ label: 'Довгота', name: 'longitude', type: 'number', optional: true, min: -180, max: 180, step: 'any', inputmode: 'decimal', value: activity?.longitude ?? '' });
  const status = h('p', { class: 'field-hint', role: 'status' });
  const locate = h('button', { type: 'button', class: 'btn btn-ghost btn-sm' }, icon('locate-fixed', 'icon icon-sm'), 'Моє розташування');
  locate.addEventListener('click', () => {
    if (!('geolocation' in navigator)) { status.textContent = 'Браузер не визначає розташування — введи координати вручну.'; return; }
    locate.disabled = true;
    status.textContent = 'Визначаємо…';
    navigator.geolocation.getCurrentPosition((pos) => {
      locate.disabled = false;
      lat.input.value = pos.coords.latitude.toFixed(5);
      lon.input.value = pos.coords.longitude.toFixed(5);
      status.textContent = 'Координати підставлено. Перевір, що це місце зустрічі, а не твій дім.';
      syncPicker();
    }, (err) => {
      locate.disabled = false;
      status.textContent = err.code === 1 ? 'Доступ до розташування заборонено — введи координати вручну.' : 'Не вдалося визначити розташування.';
    }, { enableHighAccuracy: false, timeout: 10000, maximumAge: 600000 });
  });
  // Карта вибору точки підвантажується лише за натисканням (тайли — сторонній запит).
  const pickerSlot = h('div', {});
  let picker = null;
  const pick = h('button', { type: 'button', class: 'btn btn-secondary btn-sm' }, icon('map', 'icon icon-sm'), 'Обрати на карті');
  function syncPicker() {
    if (!picker) return;
    picker.remove();
    openPicker();
  }
  function openPicker() {
    const la = lat.input.value === '' ? null : Number(lat.input.value);
    const lo = lon.input.value === '' ? null : Number(lon.input.value);
    picker = locationPicker({ lat: Number.isFinite(la) ? la : null, lon: Number.isFinite(lo) ? lo : null, onChange: (a, b) => { lat.input.value = String(a); lon.input.value = String(b); } });
    pickerSlot.replaceChildren(picker);
  }
  pick.addEventListener('click', () => { pick.hidden = true; openPicker(); });
  return h('details', { class: 'filters-more', open: Number.isFinite(activity?.latitude) },
    h('summary', {}, icon('map-pin', 'icon icon-sm'), 'Точка на карті'),
    h('div', { class: 'stack' },
      h('p', { class: 'field-hint' }, 'Точку бачать лише ти й підтверджені учасники; іншим план показується лише в межах району. Обирай публічне місце.'),
      h('div', { class: 'row-wrap' }, pick, locate), pickerSlot,
      h('div', { class: 'field-row' }, lat.el, lon.el), status));
}

function minLocalNow() {
  const p = kyivParts(new Date(Date.now() + 15 * 60000));
  const pad = (n) => String(n).padStart(2, '0');
  return `${p.year}-${pad(p.month)}-${pad(p.day)}T${pad(p.hour)}:${pad(p.minute)}`;
}

/** openActivityForm({ activity?, onSaved? }) — без activity створює новий план. */
export function openActivityForm({ activity = null, onSaved } = {}) {
  const { categories } = getState();
  const editing = Boolean(activity);
  const title = field({ label: 'Назва', name: 'title', required: true, minlength: 3, maxlength: 140, autocomplete: 'off', value: activity?.title, placeholder: 'Наприклад, настолки в суботу' });
  const category = field({
    label: 'Категорія', name: 'category_id', type: 'select', required: true,
    options: [{ value: '', label: 'Обери категорію' }, ...categories.map((c) => ({ value: c.id, label: c.name }))],
    value: activity?.category?.id ?? '',
  });
  const description = field({ label: 'Що будемо робити', name: 'description', type: 'textarea', optional: true, maxlength: 3000, rows: 3, value: activity?.description, hint: 'Опис бачать усі. Адресу пиши в полі «Місце зустрічі».' });
  const city = field({ label: 'Місто', name: 'city', required: true, minlength: 2, maxlength: 100, value: activity?.city ?? 'Львів', autocomplete: 'address-level2' });
  const location = field({
    label: 'Місце зустрічі', name: 'location', optional: true, maxlength: 160, value: activity?.location,
    placeholder: 'Кав’ярня, парк, площа',
    hint: 'Точне місце бачать лише ти й підтверджені учасники. Інші бачать місто. Обирай публічне місце.',
  });
  // Район публічний (ADR-008): за ним сторонні бачать план на карті й у пошуку поруч, без точної точки.
  const district = field({
    label: 'Район Львова', name: 'district_id', type: 'select', optional: true,
    options: [{ value: '', label: 'Не вказувати' }], value: '',
    hint: 'Видно всім. Без району план не з’явиться на карті для інших.',
  });
  lookups.districts().then((list) => {
    const select = district.el.querySelector('select');
    select.append(...(list || []).map((d) => h('option', { value: d.id, selected: d.id === activity?.district_id }, d.name)));
  }).catch(() => {});
  const startsAt = field({ label: 'Дата й час (за Києвом)', name: 'starts_at', type: 'datetime-local', required: true, min: minLocalNow(), value: activity ? toKyivInputValue(activity.starts_at) : null });
  const capacity = field({
    label: 'Скільки людей разом з тобою', name: 'max_participants', type: 'number', required: true, min: 2, max: 100, inputmode: 'numeric',
    value: activity?.max_participants ?? 4, hint: 'Від 2 до 100. Ти теж входиш у цю кількість.',
  });
  const errorBox = formError();
  const submit = submitButton(editing ? 'Зберегти зміни' : 'Опублікувати план', { block: true });
  const form = h('form', { class: 'stack', novalidate: true },
    title.el, category.el, description.el,
    h('div', { class: 'field-row' }, city.el, location.el),
    district.el,
    h('div', { class: 'field-row' }, startsAt.el, capacity.el),
    pointField(activity),
    visibilityField(activity?.visibility),
    errorBox, submit);

  const { close } = openDialog({
    title: editing ? 'Редагувати план' : 'Новий план',
    description: editing ? null : 'Опиши, що плануєш, і компанія знайдеться.',
    body: [form],
  });

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!validate(form)) return;
    const startsIso = kyivLocalToUtcIso(form.elements.starts_at.value);
    if (!startsIso || new Date(startsIso) <= new Date()) {
      showServerError(form, { fields: { starts_at: 'Обери час у майбутньому.' } });
      return;
    }
    const payload = {
      title: form.elements.title.value.trim(),
      category_id: Number(form.elements.category_id.value),
      description: form.elements.description.value.trim(),
      city: form.elements.city.value.trim(),
      location: form.elements.location.value.trim(),
      starts_at: startsIso,
      max_participants: Number(form.elements.max_participants.value),
      district_id: form.elements.district_id.value ? Number(form.elements.district_id.value) : null,
    };
    payload.visibility = form.querySelector('input[name=visibility]:checked')?.value || 'public';
    const lat = form.elements.latitude.value; const lon = form.elements.longitude.value;
    if ((lat === '') !== (lon === '')) { showServerError(form, { fields: { longitude: 'Вкажи обидві координати або жодної.' } }); return; }
    payload.latitude = lat === '' ? null : Number(lat);
    payload.longitude = lon === '' ? null : Number(lon);
    clearErrors(form);
    try {
      const saved = await withBusy(submit, () => (editing ? activities.update(activity.id, payload) : activities.create(payload)));
      close();
      toast(editing ? 'Зміни збережено' : 'План опубліковано');
      onSaved?.(saved);
    } catch (error) {
      showServerError(form, error);
    }
  });
  return close;
}

export const createPlanButton = (onSaved, { className = 'btn btn-primary', label = 'Створити план' } = {}) =>
  h('button', { type: 'button', class: className, on: { click: () => openActivityForm({ onSaved }) } }, icon('plus'), label);
