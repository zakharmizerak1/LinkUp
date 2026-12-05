// Стани завантаження, порожні стани й помилки.
import { h, icon } from '../core/dom.js';

export function skeletonCards(n = 3) {
  return h('div', { class: 'card-grid', 'aria-hidden': 'true' },
    Array.from({ length: n }, () => h('div', { class: 'skeleton skeleton-card' })));
}

export function loading(container, label = 'Завантаження…', cards = 3) {
  container.setAttribute('aria-busy', 'true');
  container.replaceChildren(h('p', { class: 'visually-hidden', role: 'status' }, label), skeletonCards(cards));
}

export function doneLoading(container) { container.removeAttribute('aria-busy'); }

/** emptyState({ iconName, title, text, action }) */
export function emptyState({ iconName = 'inbox', title, text, action, headingLevel = 'h2' }) {
  return h('div', { class: 'empty-state' },
    icon(iconName, 'icon icon-lg'),
    h(headingLevel, {}, title),
    text ? h('p', {}, text) : null,
    action || null);
}

const TITLES = { 0: 'Немає з’єднання', 401: 'Потрібно увійти', 403: 'Немає доступу', 404: 'Не знайдено', 429: 'Забагато запитів' };

/** Стан помилки з кнопкою повтору. error — ApiError з api.js. */
export function errorState(error, retry, { headingLevel = 'h2' } = {}) {
  const status = error?.status;
  const canRetry = retry && status !== 403 && status !== 404;
  return h('div', { class: 'empty-state error-state', role: 'alert' },
    icon(status === 0 ? 'wifi-off' : status === 403 ? 'lock' : 'circle-alert', 'icon icon-lg'),
    h(headingLevel, {}, TITLES[status] || 'Не вдалося завантажити'),
    h('p', {}, error?.message || 'Спробуй ще раз.'),
    status === 401 ? h('a', { class: 'btn btn-primary', href: '/login' }, icon('log-in'), 'Увійти')
      : canRetry ? h('button', { type: 'button', class: 'btn btn-secondary', on: { click: retry } }, icon('arrow-right'), 'Спробувати ще раз') : null);
}
