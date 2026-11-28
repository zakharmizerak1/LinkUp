// Єдиний клієнт API LinkUp.
//  * JSON-запити до того самого джерела (credentials: 'same-origin' — готово до HttpOnly cookie);
//  * поки backend видає bearer-токен — заголовок Authorization із session.js;
//  * CSRF: якщо сервер почне ставити cookie `linkup_csrf`, клієнт автоматично надсилатиме її значення
//    в заголовку X-CSRF-Token для POST/PUT/PATCH/DELETE (double-submit, CODEX_HANDOFF H-06);
//  * скасування застарілих запитів через ключ (`key`), напр. пошук під час введення;
//  * усі помилки — ApiError з українським повідомленням (errors.js).

import { ApiError, toApiError, networkError, abortedError } from './errors.js';
import { authHeader, clearSession, getToken } from '../core/session.js';

export { ApiError };

const UNSAFE = new Set(['POST', 'PUT', 'PATCH', 'DELETE']);
const inflight = new Map();
let pending = 0;

function readCookie(name) {
  const match = document.cookie.split('; ').find((row) => row.startsWith(`${name}=`));
  return match ? decodeURIComponent(match.slice(name.length + 1)) : null;
}

function setBusy(delta) {
  pending = Math.max(0, pending + delta);
  document.documentElement.toggleAttribute('data-loading', pending > 0);
}

/**
 * @param {string} path шлях без префікса /api, напр. '/activities?city=Львів'
 * @param {{method?:string, body?:any, key?:string, signal?:AbortSignal}} options
 */
export async function api(path, { method = 'GET', body, key, signal } = {}) {
  if (!path.startsWith('/')) throw new Error('API path must start with /');
  const upper = method.toUpperCase();

  let controller = null;
  if (key) {
    inflight.get(key)?.abort();
    controller = new AbortController();
    inflight.set(key, controller);
  }
  const headers = { Accept: 'application/json', ...authHeader() };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (UNSAFE.has(upper)) {
    const csrf = readCookie('linkup_csrf');
    if (csrf) headers['X-CSRF-Token'] = csrf;
  }

  const hadToken = Boolean(getToken());
  setBusy(1);
  let response;
  try {
    response = await fetch(`/api${path}`, {
      method: upper,
      headers,
      credentials: 'same-origin',
      cache: 'no-store',
      body: body === undefined ? undefined : JSON.stringify(body),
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
    const error = toApiError(response.status, data || {}, response.headers);
    if (response.status === 401 && hadToken) {
      // Токен прострочено або відкликано: очищаємо стан і просимо увійти знову.
      clearSession();
      window.dispatchEvent(new CustomEvent('linkup:session-expired'));
    }
    throw error;
  }
  return data;
}

export const isAborted = (error) => error instanceof ApiError && error.kind === 'aborted';
