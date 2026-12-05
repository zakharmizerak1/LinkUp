// Кнопка «Показати ще» для списків з пагінацією offset/limit.
// Сервер повертає { items, has_more }; кнопка видна, поки has_more === true.
import { h, announce } from '../core/dom.js';
import { toastError } from './toast.js';

/**
 * loadMore({ fetchPage(offset) → Promise<{items, has_more}>, append(items) }) → { node, update(page, shownCount) }
 */
export function loadMore({ fetchPage, append }) {
  let offset = 0;
  const button = h('button', { type: 'button', class: 'btn btn-secondary' }, 'Показати ще');
  const node = h('div', { class: 'load-more', hidden: true }, button);

  button.addEventListener('click', async () => {
    button.disabled = true;
    try {
      const page = await fetchPage(offset);
      append(page.items);
      update(page, offset + page.items.length);
      announce(`Додано ще ${page.items.length}`);
    } catch (error) {
      toastError(error.message);
    } finally {
      button.disabled = false;
    }
  });

  /** Після першої сторінки (або наступної): запам'ятовує, скільки вже показано. */
  function update(page, shown) {
    offset = shown;
    node.hidden = !page.has_more;
  }
  return { node, update };
}
