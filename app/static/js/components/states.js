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
export function errorState(error, retry) {
  const offline = error?.kind === 'network';
  return h('div', { class: 'empty-state error-state', role: 'alert' },
    icon(offline ? 'wifi-off' : 'circle-alert', 'icon icon-lg'),
    h('h2', {}, offline ? 'Немає зʼєднання' : 'Не вдалося завантажити'),
    h('p', {}, error?.message || 'Спробуй ще раз.'),
    retry ? h('button', { type: 'button', class: 'btn btn-secondary', on: { click: retry } }, icon('arrow-right'), 'Спробувати ще раз') : null);
}
