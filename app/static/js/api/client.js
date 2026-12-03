// Єдиний клієнт API LinkUp.
//  * JSON-запити до того самого джерела; сесія — HttpOnly cookie, яку браузер додає сам (H-05);
//  * CSRF (H-06): для POST/PUT/PATCH/DELETE значення cookie `linkup_csrf` (`__Host-linkup_csrf` у production)
//    іде в заголовку X-CSRF-Token. Якщо сервер відхилив токен як застарілий, клієнт один раз оновлює його
//    через GET /api/auth/session і повторює запит;
//  * скасування застарілих запитів через ключ (`key`), напр. пошук під час введення;
//  * усі помилки — ApiError з українським повідомленням (errors.js).

import { ApiError, toApiError, networkError, abortedError } from './errors.js';
import { clearSession, isSignedIn } from '../core/session.js';

export { ApiError };

const UNSAFE = new Set(['POST', 'PUT', 'PATCH', 'DELETE']);
const inflight = new Map();
let pending = 0;

function readCookie(name) {
  const match = document.cookie.split('; ').find((row) => row.startsWith(`${name}=`));
  return match ? decodeURIComponent(match.slice(name.length + 1)) : null;
}

export function csrfToken() {
  return readCookie('__Host-linkup_csrf') || readCookie('linkup_csrf');
}

async function refreshCsrf() {
  try {
    await fetch('/api/auth/session', { credentials: 'same-origin', cache: 'no-store', headers: { Accept: 'application/json' } });
  } catch { /* повторний запит покаже помилку мережі */ }
}

function setBusy(delta) {
  pending = Math.max(0, pending + delta);
  document.documentElement.toggleAttribute('data-loading', pending > 0);
}

/**
 * @param {string} path шлях без префікса /api, напр. '/activities?city=Львів'
 * @param {{method?:string, body?:any, key?:string, signal?:AbortSignal}} options
 */
export async function api(path, { method = 'GET', body, key, signal, retried = false } = {}) {
  if (!path.startsWith('/')) throw new Error('API path must start with /');
  const upper = method.toUpperCase();

  let controller = null;
  if (key) {
    inflight.get(key)?.abort();
    controller = new AbortController();
    inflight.set(key, controller);
  }
  const headers = { Accept: 'application/json' };
  // Файл (Blob/File) іде сирими байтами з його типом (фото профілю), решта — JSON.
  const raw = typeof Blob !== 'undefined' && body instanceof Blob;
  if (body !== undefined) headers['Content-Type'] = raw ? (body.type || 'application/octet-stream') : 'application/json';
  if (UNSAFE.has(upper)) {
    const csrf = csrfToken();
    if (csrf) headers['X-CSRF-Token'] = csrf;
  }

  const hadSession = isSignedIn();
  setBusy(1);
  let response;
  try {
    response = await fetch(`/api${path}`, {
      method: upper,
      headers,
      credentials: 'same-origin',
      cache: 'no-store',
      body: body === undefined ? undefined : raw ? body : JSON.stringify(body),
      signal: controller?.signal || signal,
    });
  } catch (error) {
    throw error?.name === 'AbortError' ? abortedError() : networkError();
  } finally {
    setBusy(-1);
    if (key && inflight.get(key) === controller) inflight.delete(key);
  }

  if (response.status === 204) return null;
  let data = null;
  const type = response.headers.get('Content-Type') || '';
  if (type.includes('application/json')) data = await response.json().catch(() => null);

  if (!response.ok) {
    if (response.status === 403 && data?.code === 'csrf_token' && !retried) {
      await refreshCsrf();
      return api(path, { method, body, key, signal, retried: true });
    }
    const error = toApiError(response.status, data || {}, response.headers);
    if (response.status === 401 && hadSession) {
      // Сесію прострочено або відкликано (вихід на іншому пристрої, зміна пароля): просимо увійти знову.
      clearSession();
      window.dispatchEvent(new CustomEvent('linkup:session-expired'));
    }
    throw error;
  }
  return data;
}

export const isAborted = (error) => error instanceof ApiError && error.kind === 'aborted';
