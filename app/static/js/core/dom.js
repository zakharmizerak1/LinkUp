// Безпечне створення DOM без innerHTML для даних (SEC: XSS, FE-01).
// Рядки завжди стають текстовими вузлами. Атрибути-обробники (on*) і небезпечні URL заборонені.

import { safeUrl } from './url.js';

const URL_ATTRS = new Set(['href', 'src', 'action', 'formaction', 'xlink:href']);
const SVG_NS = 'http://www.w3.org/2000/svg';

/**
 * h('a', { href: '/explore', class: 'btn' }, 'Плани', icon('arrow-right'))
 * Властивості:
 *   class, dataset{}, aria-*, звичайні атрибути;
 *   on: { click: fn } — обробники подій;
 *   true → порожній атрибут, false/null/undefined → атрибут не ставиться.
 */
export function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  applyProps(el, props);
  append(el, children);
  return el;
}

function applyProps(el, props) {
  for (const [key, value] of Object.entries(props || {})) {
    if (value === false || value == null) continue;
    if (key === 'on') {
      for (const [event, handler] of Object.entries(value)) el.addEventListener(event, handler);
    } else if (key === 'dataset') {
      for (const [k, v] of Object.entries(value)) if (v != null) el.dataset[k] = String(v);
    } else if (key === 'text') {
      el.textContent = String(value);
    } else if (/^on/i.test(key)) {
      throw new Error(`Inline handler attribute "${key}" is not allowed; use { on: { ... } }`);
    } else if (URL_ATTRS.has(key.toLowerCase())) {
      const safe = safeUrl(String(value), location.origin);
      if (safe) el.setAttribute(key, safe);
    } else if (key === 'value' && 'value' in el) {
      el.value = String(value);
    } else if (key === 'checked' || key === 'selected' || key === 'disabled' || key === 'hidden' || key === 'required' || key === 'multiple') {
      el[key] = Boolean(value);
      if (value === true && key !== 'checked' && key !== 'selected') el.setAttribute(key, '');
    } else {
      el.setAttribute(key, value === true ? '' : String(value));
    }
  }
}

/** Додає дітей: рядки й числа — як текст, масиви — розгортає, null — пропускає. */
export function append(parent, children) {
  for (const child of children.flat(Infinity)) {
    if (child == null || child === false) continue;
    parent.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return parent;
}

/** Замінює вміст контейнера. */
export function mount(container, ...children) {
  container.replaceChildren();
  return append(container, children);
}

/** Іконка зі спрайта /static/icons.svg (лише ID з білого списку символів спрайта). */
export function icon(name, className = 'icon') {
  const svg = document.createElementNS(SVG_NS, 'svg');
  svg.setAttribute('class', className);
  svg.setAttribute('aria-hidden', 'true');
  svg.setAttribute('focusable', 'false');
  const use = document.createElementNS(SVG_NS, 'use');
  use.setAttribute('href', `/static/icons.svg#${String(name).replace(/[^a-z0-9-]/g, '')}`);
  svg.append(use);
  return svg;
}

/** Клонує <template id="..."> з index.html. */
export function template(id) {
  const tpl = document.getElementById(id);
  return tpl ? tpl.content.firstElementChild.cloneNode(true) : null;
}

export const $ = (selector, root = document) => root.querySelector(selector);
export const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

let idCounter = 0;
export const uid = (prefix = 'id') => `${prefix}-${++idCounter}`;

/** Оголошення для скрінрідера (aria-live). */
export function announce(message) {
  const region = document.getElementById('sr-announcer');
  if (!region) return;
  region.textContent = '';
  requestAnimationFrame(() => { region.textContent = message; });
}
