// Тости: успіх — role="status", помилка — role="alert". До двох одночасно, 4 с, пауза при наведенні/фокусі.
import { h, icon } from '../core/dom.js';

const MAX = 2;
const DURATION = 4000;

export function toast(message, { type = 'success' } = {}) {
  const root = document.getElementById('toasts');
  if (!root) return;
  while (root.children.length >= MAX) root.firstElementChild.remove();
  const close = h('button', { type: 'button', class: 'btn btn-icon btn-sm', 'aria-label': 'Закрити сповіщення' }, icon('x', 'icon icon-sm'));
  const item = h('div', { class: `toast${type === 'error' ? ' toast-error' : ''}`, role: type === 'error' ? 'alert' : 'status' },
    h('p', {}, message), close);
  let timer = null;
  const remove = () => {
    clearTimeout(timer);
    item.classList.add('is-leaving');
    setTimeout(() => item.remove(), 200);
  };
  const start = () => { clearTimeout(timer); timer = setTimeout(remove, DURATION); };
  close.addEventListener('click', remove);
  item.addEventListener('mouseenter', () => clearTimeout(timer));
  item.addEventListener('mouseleave', start);
  item.addEventListener('focusin', () => clearTimeout(timer));
  item.addEventListener('focusout', start);
  root.append(item);
  start();
}

export const toastError = (message) => toast(message, { type: 'error' });
