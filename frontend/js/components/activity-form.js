// Діалог створення й редагування плану (активності). Час вводиться за Києвом і надсилається в UTC.
import { h, icon } from '../core/dom.js';
import { getState } from '../core/store.js';
import { api } from '../api.js';
import { openDialog } from './dialog.js';
import { field, validate, showServerError, formError, submitButton, withBusy } from './form.js';
import { kyivLocalToUtcIso, toKyivInputValue } from '../core/format.js';
import { pointPicker } from './map.js';
import { toast } from './toast.js';

const options = (list, empty) => [{ value: '', label: empty }, ...list.map((x) => ({ value: x.id, label: x.name }))];

/** Необов'язкова точка на карті: її бачать лише організатор і прийняті учасники. */
function pointField(exactPoint) {
  const lat = field({ label: 'Широта', name: 'latitude', type: 'number', optional: true, min: 49.7, max: 49.95, step: 'any', value: exactPoint?.lat ?? '' });
  const lon = field({ label: 'Довгота', name: 'longitude', type: 'number', optional: true, min: 23.85, max: 24.2, step: 'any', value: exactPoint?.lon ?? '' });
  const slot = h('div', {});
  const open = h('button', { type: 'button', class: 'btn btn-secondary btn-sm' }, icon('map', 'icon icon-sm'), 'Обрати на карті');
  open.addEventListener('click', () => {
    open.hidden = true;
    slot.replaceChildren(pointPicker({
      lat: exactPoint?.lat ?? null,
      lon: exactPoint?.lon ?? null,
      onChange: (a, b) => { lat.input.value = String(a); lon.input.value = String(b); },
    }));
  });
  return h('details', { class: 'filters-more', open: Boolean(exactPoint) },
    h('summary', {}, icon('map-pin', 'icon icon-sm'), 'Точка на карті'),
    h('div', { class: 'stack' },
      h('p', { class: 'field-hint' }, 'Точку бачать лише ти й прийняті учасники; іншим показується центр району.'),
      open, slot, h('div', { class: 'field-row' }, lat.el, lon.el)));
}

function readForm(form) {
  const value = (name) => form.elements[name].value.trim();
  const number = (name) => (value(name) === '' ? null : Number(value(name)));
  return {
    title: value('title'),
    description: value('description'),
    category_id: Number(value('category_id')),
    district_id: Number(value('district_id')),
    location: value('location'),
    latitude: number('latitude'),
    longitude: number('longitude'),
    starts_at: kyivLocalToUtcIso(value('starts_at')),
    max_participants: Number(value('max_participants')),
  };
}

/** openActivityForm({ activity?, onSaved? }) — без activity створює нову активність. */
export function openActivityForm({ activity = null, onSaved } = {}) {
  const { categories, districts } = getState();
  const editing = Boolean(activity);
  const fields = [
    field({ label: 'Назва', name: 'title', required: true, minlength: 3, maxlength: 120, value: activity?.title, placeholder: 'Наприклад, настолки в суботу' }),
    field({ label: 'Категорія', name: 'category_id', type: 'select', required: true, options: options(categories, 'Обери категорію'), value: activity?.category_id }),
    field({ label: 'Що будемо робити', name: 'description', type: 'textarea', optional: true, maxlength: 2000, rows: 3, value: activity?.description }),
    field({ label: 'Район Львова', name: 'district_id', type: 'select', required: true, options: options(districts, 'Обери район'), value: activity?.district_id, hint: 'Район бачать усі.' }),
    field({ label: 'Місце зустрічі', name: 'location', required: true, minlength: 2, maxlength: 200, value: activity?.location, placeholder: 'Кав’ярня, парк, площа', hint: 'Точну адресу бачать лише ти й прийняті учасники. Обирай публічне місце.' }),
    field({ label: 'Дата й час (за Києвом)', name: 'starts_at', type: 'datetime-local', required: true, value: activity ? toKyivInputValue(activity.starts_at) : null }),
    field({ label: 'Скільки людей разом з тобою', name: 'max_participants', type: 'number', required: true, min: 2, max: 50, value: activity?.max_participants ?? 4, hint: 'Від 2 до 50. Ти теж входиш у цю кількість.' }),
  ];
  const exactPoint = activity?.point?.exact ? activity.point : null;
  const errorBox = formError();
  const submit = submitButton(editing ? 'Зберегти зміни' : 'Опублікувати план', { block: true });
  const form = h('form', { class: 'stack', novalidate: true }, fields.map((f) => f.el), pointField(exactPoint), errorBox, submit);

  const { close } = openDialog({ title: editing ? 'Редагувати план' : 'Новий план', body: [form] });

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!validate(form)) return;
    const data = readForm(form);
    if (!data.starts_at || new Date(data.starts_at) <= new Date()) {
      showServerError(form, { fields: { starts_at: 'Обери час у майбутньому.' } });
      return;
    }
    if ((data.latitude === null) !== (data.longitude === null)) {
      showServerError(form, { fields: { longitude: 'Вкажи обидві координати або жодної.' } });
      return;
    }
    try {
      const saved = await withBusy(submit, () => (editing
        ? api(`/activities/${activity.id}`, { method: 'PUT', body: data })
        : api('/activities', { method: 'POST', body: data })));
      close();
      toast(editing ? 'Зміни збережено' : 'План опубліковано');
      onSaved?.(saved);
    } catch (error) {
      showServerError(form, error);
    }
  });
}

export const createButton = (onSaved, { className = 'btn btn-primary', label = 'Створити план' } = {}) =>
  h('button', { type: 'button', class: className, on: { click: () => openActivityForm({ onSaved }) } }, icon('plus'), label);
