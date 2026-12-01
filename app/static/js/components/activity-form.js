// Діалог створення й редагування плану. Час вводиться за Києвом і надсилається в UTC (SEC-017).
import { h, icon } from '../core/dom.js';
import { getState } from '../core/store.js';
import { activities } from '../api/endpoints.js';
import { openDialog } from './dialog.js';
import { field, validate, showServerError, formError, submitButton, withBusy, clearErrors } from './form.js';
import { kyivLocalToUtcIso, toKyivInputValue, kyivParts } from '../core/format.js';
import { toast, toastError } from './toast.js';

// Приватні плани (activities.visibility, SOCIAL_PACKAGE) вмикаються, коли сервер почав віддавати поле
// `visibility`. Інакше параметр був би мовчки проігнорований і «приватний» план став би публічним.
let visibilitySupported = false;
/** Викликається для кожної отриманої активності: фіксує, що сервер підтримує видимість. */
export function noteActivityShape(activity) {
  if (activity && typeof activity === 'object' && 'visibility' in activity) visibilitySupported = true;
}
export const supportsVisibility = () => visibilitySupported;

function visibilityField(current) {
  const enabled = visibilitySupported;
  const option = (value, label, hint) => h('label', { class: 'check-row' },
    h('input', { type: 'radio', name: 'visibility', value, checked: (current || 'public') === value, disabled: !enabled }),
    h('span', {}, h('span', { class: 'check-title' }, label), h('span', { class: 'muted small' }, hint)));
  return h('fieldset', { class: 'field' },
    h('legend', { class: 'field-label' }, 'Хто бачить план'),
    option('public', 'Усі', 'План зʼявиться в каталозі.'),
    option('private', 'Лише запрошені', 'Бачать запрошені друзі, учасники та ти. Запросити можна на сторінці плану.'),
    enabled ? null : h('p', { class: 'field-hint' }, 'Приватні плани зʼявляться, щойно їх підключать на сервері. Поки що всі плани публічні.'));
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
    };
    const wanted = form.querySelector('input[name=visibility]:checked')?.value;
    if (visibilitySupported && wanted) payload.visibility = wanted;
    clearErrors(form);
    try {
      const saved = await withBusy(submit, () => (editing ? activities.update(activity.id, payload) : activities.create(payload)));
      close();
      toast(editing ? 'Зміни збережено' : 'План опубліковано');
      if (payload.visibility && saved?.visibility !== payload.visibility) toastError('Сервер не застосував видимість плану. Перевір налаштування на сторінці плану.');
      onSaved?.(saved);
    } catch (error) {
      showServerError(form, error);
    }
  });
  return close;
}

export const createPlanButton = (onSaved, { className = 'btn btn-primary', label = 'Створити план' } = {}) =>
  h('button', { type: 'button', class: className, on: { click: () => openActivityForm({ onSaved }) } }, icon('plus'), label);
