// Безпечна робота з URL. Чисті функції — тестуються через `node --test`.

const SAFE_SCHEMES = new Set(['http:', 'https:']);

/**
 * Перевіряє посилання перед вставкою в href/src.
 * Дозволено лише відносні шляхи сайту та http(s). javascript:, data:, vbscript: та інші схеми відхиляються.
 * @returns {string|null} нормалізоване посилання або null
 */
export function safeUrl(value, base = 'https://linkup.invalid') {
  if (typeof value !== 'string') return null;
  const trimmed = value.trim();
  if (!trimmed || /[\u0000-\u001f]/.test(trimmed)) return null;
  let url;
  try { url = new URL(trimmed, base); } catch { return null; }
  if (!SAFE_SCHEMES.has(url.protocol)) return null;
  return url.origin === new URL(base).origin ? url.pathname + url.search + url.hash : url.href;
}

/**
 * Адреса повернення після входу (?next=...). Лише внутрішні шляхи цього сайту,
 * без протоколу, без `//host` та зворотних слешів — захист від відкритого перенаправлення.
 */
export function safeNextPath(value, fallback = '/') {
  if (typeof value !== 'string' || !value.startsWith('/') || value.startsWith('//') || value.includes('\\')) return fallback;
  try {
    const base = 'https://linkup.invalid';
    const url = new URL(value, base);
    if (url.origin !== base) return fallback;
    if (url.pathname.startsWith('/api/') || url.pathname.startsWith('/static/')) return fallback;
    return url.pathname + url.search + url.hash;
  } catch {
    return fallback;
  }
}

/** Ціле додатне число з рядка (ID в URL) або null. */
export function positiveInt(value) {
  if (typeof value !== 'string' && typeof value !== 'number') return null;
  const s = String(value);
  if (!/^\d{1,9}$/.test(s)) return null;
  const n = Number(s);
  return n > 0 ? n : null;
}
