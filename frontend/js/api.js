// Єдиний клієнт API. Усі запити йдуть на той самий сайт (/api/...).
//  * Сесія — HttpOnly cookie, яку браузер додає сам; JavaScript її не бачить.
//  * Для запитів, що змінюють дані, додаємо CSRF-токен, отриманий від сервера після входу.
//  * Помилки перетворюються на ApiError з українським повідомленням і помилками полів форми.

let csrfToken = null;

export function setCsrfToken(token) { csrfToken = token || null; }

export class ApiError extends Error {
  constructor(status, message, fields = {}) {
    super(message);
    this.status = status;
    this.fields = fields;
  }
}

const STATUS_MESSAGES = {
  401: 'Потрібно увійти.',
  403: 'Немає доступу.',
  404: 'Не знайдено.',
  409: 'Дію не виконано через конфлікт даних.',
  413: 'Файл завеликий.',
  422: 'Перевір поля форми.',
  429: 'Забагато спроб. Спробуй пізніше.',
};

/**
 * api('/activities?limit=12') → дані JSON або null для відповіді 204.
 * @param {string} path шлях без /api
 * @param {{method?: string, body?: any}} options body — об'єкт (JSON) або файл (Blob)
 */
export async function api(path, { method = 'GET', body } = {}) {
  const headers = { Accept: 'application/json' };
  const isFile = body instanceof Blob;
  if (body !== undefined) headers['Content-Type'] = isFile ? body.type : 'application/json';
  if (method !== 'GET' && csrfToken) headers['X-CSRF-Token'] = csrfToken;

  let response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers,
      credentials: 'same-origin',
      body: body === undefined ? undefined : isFile ? body : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, 'Немає з’єднання з сервером. Перевір інтернет і спробуй ще раз.');
  }

  if (response.status === 204) return null;
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    // Сервер повертає detail українською; для невідомих випадків беремо загальне повідомлення.
    const message = typeof data?.detail === 'string' ? data.detail : STATUS_MESSAGES[response.status] || 'Сталася помилка. Спробуй ще раз.';
    if (response.status === 401 && path !== '/auth/login') window.dispatchEvent(new CustomEvent('linkup:signed-out'));
    throw new ApiError(response.status, message, data?.fields || {});
  }
  return data;
}

/** Рядок запиту з об'єкта, без порожніх значень: query({ q: 'кіно', page: '' }) → '?q=кіно'. */
export function query(params) {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    for (const item of [].concat(value)) if (item !== '' && item != null) search.append(key, item);
  }
  const text = search.toString();
  return text ? `?${text}` : '';
}
