// Поля форм із видимими мітками, підказками та помилками біля поля (WCAG 3.3.1, 3.3.3).
// Клієнтська перевірка — лише для зручності. Остаточну перевірку робить сервер; його помилки (ApiError.fields)
// показуються на тих самих місцях.
import { h, icon, uid } from '../core/dom.js';

const NOT_BLANK = '.*\\S.*';

/**
 * field({ label, name, type, required, hint, optional, ...attrs }) → { el, input, error }
 * type: text | email | password | textarea | select | number | datetime-local | date
 */
export function field({ label, name, type = 'text', hint, optional = false, options, value, ...attrs }) {
  const id = uid(`f-${name}`);
  const hintId = hint ? `${id}-hint` : null;
  const errorId = `${id}-error`;
  const describedBy = [hintId, errorId].filter(Boolean).join(' ');
  let input;
  const common = { id, name, 'aria-describedby': describedBy, ...attrs };
  if (type === 'textarea') {
    input = h('textarea', { class: 'textarea', ...common }, value ?? '');
  } else if (type === 'select') {
    input = h('select', { class: 'select', ...common },
      (options || []).map((o) => h('option', { value: o.value, selected: String(o.value) === String(value ?? '') }, o.label)));
  } else {
    // Для текстових обов'язкових полів — заборона значень із самих пробілів (SEC-013).
    const pattern = attrs.required && ['text', 'password'].includes(type) && !attrs.pattern ? NOT_BLANK : attrs.pattern;
    input = h('input', { class: 'input', type, value: value ?? null, ...common, pattern });
  }
  const error = h('p', { id: errorId, class: 'field-error' });
  const el = h('div', { class: 'field' },
    h('label', { class: 'field-label', for: id }, label, optional ? h('span', { class: 'optional' }, ' (необов’язково)') : null),
    input,
    hint ? h('p', { id: hintId, class: 'field-hint' }, hint) : null,
    error);
  return { el, input, error };
}

/** Повідомлення браузерної валідації українською. */
function nativeMessage(input) {
  const v = input.validity;
  if (v.valueMissing) return 'Заповни це поле.';
  if (v.typeMismatch && input.type === 'email') return 'Введи email у форматі name@example.com.';
  if (v.patternMismatch) return 'Поле не може складатися лише з пробілів.';
  if (v.tooShort) return `Мінімум ${input.minLength} символів.`;
  if (v.tooLong) return `Максимум ${input.maxLength} символів.`;
  if (v.rangeUnderflow) return `Не менше ${input.min}.`;
  if (v.rangeOverflow) return `Не більше ${input.max}.`;
  if (v.badInput) return 'Перевір формат значення.';
  return input.validationMessage || 'Перевір це поле.';
}

function setFieldError(input, message) {
  const error = document.getElementById(`${input.id}-error`);
  if (message) {
    input.setAttribute('aria-invalid', 'true');
    if (error) { error.replaceChildren(icon('circle-alert', 'icon icon-sm'), document.createTextNode(message)); }
  } else {
    input.removeAttribute('aria-invalid');
    error?.replaceChildren();
  }
}

export function clearErrors(form) {
  form.querySelectorAll('[aria-invalid]').forEach((input) => setFieldError(input, ''));
  const summary = form.querySelector('[data-form-error]');
  if (summary) { summary.hidden = true; summary.replaceChildren(); }
}

/** Перевіряє форму нативно; показує першу помилку біля кожного поля; фокус на першому некоректному полі. */
export function validate(form) {
  clearErrors(form);
  let first = null;
  for (const input of form.querySelectorAll('input, select, textarea')) {
    if (input.disabled || input.type === 'hidden') continue;
    if (input.tagName !== 'SELECT' && input.type !== 'checkbox' && typeof input.value === 'string' && input.required && !input.value.trim()) {
      setFieldError(input, 'Заповни це поле.');
      first ??= input;
      continue;
    }
    if (!input.checkValidity()) { setFieldError(input, nativeMessage(input)); first ??= input; }
  }
  first?.focus();
  return !first;
}

/** Показує помилку сервера: по полях (ApiError.fields) і загальне повідомлення над кнопкою. */
export function showServerError(form, error) {
  let focused = false;
  for (const [name, message] of Object.entries(error?.fields || {})) {
    const input = form.elements.namedItem(name);
    if (input instanceof HTMLElement && input.id) {
      setFieldError(input, message);
      if (!focused) { input.focus(); focused = true; }
    }
  }
  const unmatched = Object.keys(error?.fields || {}).filter((n) => !(form.elements.namedItem(n) instanceof HTMLElement));
  const summary = form.querySelector('[data-form-error]');
  if (summary && (!focused || unmatched.length || !Object.keys(error?.fields || {}).length)) {
    summary.hidden = false;
    summary.replaceChildren(icon('circle-alert', 'icon icon-sm'), h('div', {}, error?.message || 'Сталася помилка.'));
    if (!focused) summary.focus();
  }
}

/** Блок загальної помилки форми. */
export const formError = () => h('div', { class: 'alert alert-danger', role: 'alert', tabindex: '-1', hidden: true, dataset: { formError: '' } });

/** Кнопка надсилання з індикатором завантаження. */
export function submitButton(label, { variant = 'primary', block = false } = {}) {
  return h('button', { type: 'submit', class: `btn btn-${variant}${block ? ' btn-block' : ''}` }, h('span', { class: 'btn-label' }, label));
}

export async function withBusy(button, task) {
  const label = button.querySelector('.btn-label');
  const spinner = h('span', { class: 'spinner', 'aria-hidden': 'true' });
  button.disabled = true;
  button.setAttribute('aria-busy', 'true');
  label?.before(spinner);
  try { return await task(); } finally {
    spinner.remove();
    button.disabled = false;
    button.removeAttribute('aria-busy');
  }
}

/** Чипи-чекбокси (мультивибір) з легендою. */
export function chipGroup({ legend, name, items, selected = [], hint }) {
  const legendId = uid('legend');
  return h('fieldset', { class: 'field' },
    h('legend', { class: 'field-label', id: legendId }, legend),
    hint ? h('p', { class: 'field-hint' }, hint) : null,
    h('div', { class: 'chips' },
      items.map((item) => h('label', { class: 'chip' },
        h('input', { type: 'checkbox', name, value: String(item.id), checked: selected.includes(item.id) }),
        h('span', {}, icon('check', 'icon chip-check'), item.name)))));
}

/** Значення обраних чипів як масив чисел. */
export const checkedIds = (form, name) => [...form.querySelectorAll(`input[name="${name}"]:checked`)].map((i) => Number(i.value)).filter(Number.isInteger);
