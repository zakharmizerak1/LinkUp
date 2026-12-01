// Кнопка «Показати ще» для серверної пагінації. Новий запит фільтрів скасовує старий (ключ у api()).
import { h, announce } from '../core/dom.js';
import { isAborted } from '../api/client.js';
import { readPage } from '../api/pagination.js';
import { toastError } from './toast.js';

/**
 * loadMore({ fetchPage(offset) → Promise<Page>, append(items), onNext?(offset|null), label? }) → { node, setNext(offset|null) }
 * Кнопка прихована, доки сервер не повідомив `next_offset`.
 */
export function loadMore({ fetchPage, append, onNext, label = 'Показати ще' }) {
  let next = null;
  const button = h('button', { type: 'button', class: 'btn btn-secondary' }, label);
  const node = h('div', { class: 'load-more' }, button);
  const sync = () => { node.hidden = next === null; };
  button.addEventListener('click', async () => {
    if (next === null || button.disabled) return;
    button.disabled = true;
    button.setAttribute('aria-busy', 'true');
    try {
      const page = readPage(await fetchPage(next));
      append(page.items);
      next = page.next;
      onNext?.(next);
      sync();
      announce(page.items.length ? `Додано ще ${page.items.length}` : 'Більше нічого немає');
    } catch (error) {
      if (!isAborted(error)) toastError(error.message);
    } finally {
      button.disabled = false;
      button.removeAttribute('aria-busy');
    }
  });
  sync();
  return { node, setNext(value) { next = value ?? null; sync(); } };
}
