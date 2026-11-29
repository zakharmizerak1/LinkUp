// Діалог створення й редагування плану. Час вводиться за Києвом і надсилається в UTC (SEC-017).
import { h, icon } from '../core/dom.js';
import { getState } from '../core/store.js';
import { activities } from '../api/endpoints.js';
import { openDialog } from './dialog.js';
import { field, validate, showServerError, formError, submitButton, withBusy, clearErrors } from './form.js';
import { kyivLocalToUtcIso, toKyivInputValue, kyivParts } from '../core/format.js';
import { toast } from './toast.js';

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
    h('div', { class: 'field-row' }, startsAt.el, capacity.el),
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
    };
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
