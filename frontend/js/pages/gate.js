// Екран «потрібно увійти» для сторінок, доступних лише після входу.
import { h, icon } from '../core/dom.js';
import { getState } from '../core/store.js';

/** Повертає true, якщо користувач увійшов; інакше малює запрошення увійти. */
export function requireUser(container, title, text = 'Увійди або створи акаунт, щоб продовжити.') {
  if (getState().me) return true;
  const next = encodeURIComponent(location.pathname + location.search);
  container.append(h('section', { class: 'page container-narrow' },
    h('div', { class: 'empty-state' },
      icon('lock', 'icon icon-lg'),
      h('h1', {}, title),
      h('p', {}, text),
      h('div', { class: 'empty-actions' },
        h('a', { class: 'btn btn-primary', href: `/login?next=${next}` }, icon('log-in'), 'Увійти'),
        h('a', { class: 'btn btn-secondary', href: `/register?next=${next}` }, 'Створити акаунт')))));
  return false;
}
