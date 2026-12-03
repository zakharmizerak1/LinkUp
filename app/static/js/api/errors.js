// Перетворення відповідей API на зрозумілі українські повідомлення.
// Чисті функції — тестуються через `node --test`.
//
// Правила безпеки:
//  * ніколи не показуємо поле `input` з 422 (там може бути пароль, SEC-012);
//  * не показуємо трасування, SQL чи технічні деталі 5xx;
//  * текст сервера показуємо лише як текст (textContent), а не HTML.

export class ApiError extends Error {
  /**
   * @param {number} status HTTP-статус (0 — мережа, -1 — скасовано)
   * @param {string} message повідомлення для людини
   * @param {Record<string,string>} fields помилки окремих полів форми
   * @param {object} extra { kind, retryAfter }
   */
  constructor(status, message, fields = {}, extra = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.fields = fields;
    this.kind = extra.kind || kindFor(status);
    this.retryAfter = extra.retryAfter ?? null;
    /** Стабільний код сервера (`email_unverified`, `invalid_token`, …) або null. */
    this.code = extra.code ?? null;
  }
}

function kindFor(status) {
  if (status === -1) return 'aborted';
  if (status === 0) return 'network';
  if (status === 401) return 'unauthorized';
  if (status === 403) return 'forbidden';
  if (status === 404) return 'not_found';
  if (status === 409) return 'conflict';
  if (status === 422 || status === 400) return 'validation';
  if (status === 429) return 'rate_limited';
  if (status === 501) return 'unavailable';
  if (status >= 500) return 'server';
  return 'unknown';
}

export const STATUS_MESSAGES = {
  0: 'Немає зʼєднання з сервером. Перевір інтернет і спробуй ще раз.',
  400: 'Перевір введені дані.',
  401: 'Потрібно увійти в акаунт.',
  403: 'Ця дія тобі недоступна.',
  404: 'Не знайдено або доступ обмежено.',
  409: 'Дію не виконано: дані вже змінилися. Онови сторінку.',
  413: 'Файл або запит завеликий.',
  422: 'Перевір поля форми.',
  429: 'Забагато спроб. Зачекай трохи й спробуй знову.',
  500: 'Щось пішло не так на сервері. Спробуй ще раз пізніше.',
};

// Повідомлення для типів помилок Pydantic v2. Значення поля `input` не використовується.
const TYPE_MESSAGES = {
  missing: () => 'Заповни це поле.',
  string_too_short: (ctx) => `Мінімум ${ctx?.min_length ?? ''} ${pluralChars(ctx?.min_length)}.`,
  string_too_long: (ctx) => `Максимум ${ctx?.max_length ?? ''} ${pluralChars(ctx?.max_length)}.`,
  greater_than_equal: (ctx) => `Значення має бути не менше ${ctx?.ge}.`,
  less_than_equal: (ctx) => `Значення має бути не більше ${ctx?.le}.`,
  int_parsing: () => 'Введи ціле число.',
  int_type: () => 'Введи ціле число.',
  datetime_parsing: () => 'Вкажи коректні дату й час.',
  datetime_from_date_parsing: () => 'Вкажи коректні дату й час.',
  string_type: () => 'Невірний формат.',
  list_type: () => 'Невірний формат.',
  json_invalid: () => 'Невірний формат запиту.',
  extra_forbidden: () => 'Зайве поле.',
};

function pluralChars(n) {
  const v = Number(n) % 100; const l = v % 10;
  if (v > 10 && v < 20) return 'символів';
  if (l === 1) return 'символ';
  if (l >= 2 && l <= 4) return 'символи';
  return 'символів';
}

/** Повідомлення валідатора сервера (наприклад «Value error, Введи коректну email-адресу») без технічного префікса. */
function cleanServerMessage(msg) {
  if (typeof msg !== 'string') return '';
  const text = msg.replace(/^Value error,\s*/i, '').trim();
  // Англомовні системні повідомлення не показуємо — для них є українські відповідники за типом.
  return /[А-Яа-яЇїІіЄєҐґ]/.test(text) ? text.slice(0, 200) : '';
}

/** Перетворює тіло відповіді з помилкою на ApiError. */
/**
 * Маршрут ще не підключено на сервері: FastAPI відповідає типовим англійським 404 «Not Found» або
 * 405 «Method Not Allowed». Власні 404 застосунку мають українське повідомлення, тож їх не сплутати.
 */
export const isRouteMissing = (status, data) => (status === 404 && data?.detail === 'Not Found') || (status === 405 && data?.detail === 'Method Not Allowed');

export const UNAVAILABLE_MESSAGE = 'Ця функція ще підключається на сервері. Спробуй пізніше.';

export function toApiError(status, data = {}, headers = null) {
  if (isRouteMissing(status, data)) return new ApiError(status, UNAVAILABLE_MESSAGE, {}, { kind: 'unavailable' });
  const retryAfterRaw = headers?.get?.('Retry-After');
  const retryAfter = retryAfterRaw && /^\d+$/.test(retryAfterRaw) ? Number(retryAfterRaw) : null;
  const detail = data?.detail;

  // Формат FastAPI/Pydantic 422: масив об'єктів { loc, msg, type, input, ctx }
  if (Array.isArray(detail)) {
    const fields = {};
    for (const item of detail) {
      const loc = Array.isArray(item?.loc) ? item.loc : [];
      const field = String(loc[loc.length - 1] ?? 'form');
      if (fields[field]) continue;
      const fromType = TYPE_MESSAGES[item?.type]?.(item?.ctx);
      fields[field] = cleanServerMessage(item?.msg) || fromType || 'Перевір це поле.';
    }
    return new ApiError(status, STATUS_MESSAGES[422], fields, { retryAfter });
  }

  // Цільовий формат (CODEX_HANDOFF H-09): { detail: "…", fields: { email: "…" } }
  const fields = {};
  if (data?.fields && typeof data.fields === 'object') {
    for (const [k, v] of Object.entries(data.fields)) if (typeof v === 'string') fields[k] = v.slice(0, 200);
  }

  let message = '';
  if (typeof detail === 'string' && status < 500) message = cleanServerMessage(detail);
  if (!message) message = STATUS_MESSAGES[status] || (status >= 500 ? STATUS_MESSAGES[500] : 'Сталася помилка.');
  if (status === 429 && retryAfter) {
    message = retryAfter < 60
      ? `Забагато спроб. Спробуй ще раз через ${Math.max(1, retryAfter)} с.`
      : `Забагато спроб. Спробуй ще раз через ${Math.ceil(retryAfter / 60)} хв.`;
  }
  const code = typeof data?.code === 'string' && /^[a-z_]{1,40}$/.test(data.code) ? data.code : null;
  return new ApiError(status, message, fields, { retryAfter, code });
}

export const networkError = () => new ApiError(0, STATUS_MESSAGES[0]);
export const abortedError = () => new ApiError(-1, 'Запит скасовано.');
