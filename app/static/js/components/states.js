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

/** emptyState({ icon, title, text, action }) */
export function emptyState({ iconName = 'inbox', title, text, action, headingLevel = 'h2' }) {
  return h('div', { class: 'empty-state' },
    icon(iconName, 'icon icon-lg'),
    h(headingLevel, {}, title),
    text ? h('p', {}, text) : null,
    action || null);
}

/** Стан помилки з повтором. Текст — з ApiError (вже безпечний, без технічних деталей). */
export function errorState(error, retry, { headingLevel = 'h2' } = {}) {
  const kind = error?.kind;
  if (kind === 'unavailable') return unavailableState({ headingLevel });
  const offline = kind === 'network';
  const titles = { network: 'Немає зʼєднання', unauthorized: 'Потрібно увійти', forbidden: 'Немає доступу', not_found: 'Не знайдено', rate_limited: 'Забагато запитів' };
  return h('div', { class: 'empty-state error-state', role: 'alert' },
    icon(offline ? 'wifi-off' : kind === 'forbidden' ? 'lock' : 'circle-alert', 'icon icon-lg'),
    h(headingLevel, {}, titles[kind] || 'Не вдалося завантажити'),
    h('p', {}, error?.message || 'Спробуй ще раз.'),
    kind === 'unauthorized' ? h('a', { class: 'btn btn-primary', href: '/welcome?auth=login' }, icon('log-in'), 'Увійти')
      : retry && kind !== 'forbidden' && kind !== 'not_found' ? h('button', { type: 'button', class: 'btn btn-secondary', on: { click: retry } }, icon('arrow-right'), 'Спробувати ще раз') : null);
}

/**
 * Функція є в інтерфейсі, але сервер ще не підключив маршрут (docs/SOCIAL_PACKAGE.md).
 * Чесний стан замість вигаданих даних.
 */
export function unavailableState({ title = 'Скоро буде доступно', text = 'Ця частина LinkUp ще підключається на сервері. Твої дані нікуди не зникли — спробуй пізніше.', headingLevel = 'h2' } = {}) {
  return h('div', { class: 'empty-state unavailable-state', role: 'status' },
    icon('loader-circle', 'icon icon-lg'), h(headingLevel, {}, title), h('p', {}, text));
}
