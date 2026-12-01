// Серверна пагінація (docs/API_CONTRACTS.md, «Пагінація»): Page<T> = { items, next_offset }.
// Чисті функції — тестуються через `node --test`.

export const PAGE_SIZE = 20;

/** Додає до параметрів запиту limit/offset; решта фільтрів лишається без змін. */
export function pageParams(params, offset = 0, limit = PAGE_SIZE) {
  const out = new URLSearchParams(params || undefined);
  out.set('limit', String(limit));
  out.set('offset', String(Math.max(0, Math.trunc(offset) || 0)));
  return out;
}

/** Нормалізує відповідь: Page<T> або старий масив → { items, next } (next = null, якщо сторінок більше немає). */
export function readPage(data) {
  if (Array.isArray(data)) return { items: data, next: null };
  const items = Array.isArray(data?.items) ? data.items : [];
  const next = Number.isSafeInteger(data?.next_offset) && data.next_offset > 0 ? data.next_offset : null;
  return { items, next };
}
