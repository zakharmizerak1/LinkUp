// Екран «потрібно увійти» для сторінок, доступних лише після входу.
import { h, icon } from '../core/dom.js';

export function signInGate(container, title, text) {
  const next = encodeURIComponent(location.pathname + location.search);
  container.append(h('section', { class: 'page container-narrow' },
    h('div', { class: 'empty-state' },
      icon('lock', 'icon icon-lg'),
      h('h1', {}, title),
      h('p', {}, text),
      h('div', { class: 'empty-actions' },
        h('a', { class: 'btn btn-primary', href: `/welcome?auth=login&next=${next}` }, icon('log-in'), 'Увійти'),
        h('a', { class: 'btn btn-secondary', href: `/welcome?auth=signup&next=${next}` }, 'Створити акаунт')))));
}
