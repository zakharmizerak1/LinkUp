// Клієнтська сесія після переходу на HttpOnly cookie (H-05) і double-submit CSRF (H-06).
// Запуск: node --test tests/frontend
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';

class MemoryStorage {
  constructor() { this.map = new Map(); }
  getItem(k) { return this.map.has(k) ? this.map.get(k) : null; }
  setItem(k, v) { this.map.set(k, String(v)); }
  removeItem(k) { this.map.delete(k); }
  keys() { return [...this.map.keys()]; }
}

globalThis.window = { localStorage: new MemoryStorage(), sessionStorage: new MemoryStorage(), dispatchEvent() {} };
globalThis.document = { cookie: '', documentElement: { toggleAttribute() {} } };

const session = await import('../../app/static/js/core/session.js');
const client = await import('../../app/static/js/api/client.js');

beforeEach(() => {
  window.localStorage = new MemoryStorage();
  window.sessionStorage = new MemoryStorage();
  document.cookie = '';
  session.markSignedIn(false);
});

test('модуль сесії не має API для збереження токена', () => {
  assert.equal(session.setToken, undefined);
  assert.equal(session.getToken, undefined);
  assert.equal(session.authHeader, undefined);
});

test('вихід стирає старі bearer-токени й персональні ключі з обох сховищ', () => {
  window.localStorage.setItem('linkup_token', 'old');
  window.sessionStorage.setItem('linkup_token', 'old');
  window.localStorage.setItem('linkup_category_prefs', '[1]');
  window.localStorage.setItem('linkup_theme', 'dark');
  session.markSignedIn(true);
  session.clearSession();
  assert.equal(session.isSignedIn(), false);
  assert.deepEqual(window.localStorage.keys(), ['linkup_theme']);
  assert.deepEqual(window.sessionStorage.keys(), []);
});

test('міграція прибирає токен попередньої версії', () => {
  window.localStorage.setItem('linkup_token', 'old');
  window.sessionStorage.setItem('linkup_token', 'old');
  session.migrateLegacyStorage();
  assert.equal(window.localStorage.getItem('linkup_token'), null);
  assert.equal(window.sessionStorage.getItem('linkup_token'), null);
});

test('CSRF-токен читається з cookie, у production — з __Host- варіанта', () => {
  document.cookie = 'theme=x; linkup_csrf=abc.def';
  assert.equal(client.csrfToken(), 'abc.def');
  document.cookie = '__Host-linkup_csrf=prod.123; linkup_csrf=dev.456';
  assert.equal(client.csrfToken(), 'prod.123');
  document.cookie = '';
  assert.equal(client.csrfToken(), null);
});

function fakeFetch(responses, calls) {
  return async (url, init) => {
    calls.push({ url, init });
    const next = responses.shift();
    return {
      ok: next.status < 400, status: next.status,
      headers: { get: (k) => (k.toLowerCase() === 'content-type' ? 'application/json' : null) },
      json: async () => next.body,
    };
  };
}

test('POST несе X-CSRF-Token і не несе Authorization; GET — без CSRF', async () => {
  const calls = [];
  globalThis.fetch = fakeFetch([{ status: 200, body: {} }, { status: 200, body: [] }], calls);
  document.cookie = 'linkup_csrf=tok.1';
  await client.api('/activities', { method: 'POST', body: { title: 'x' } });
  await client.api('/activities');
  assert.equal(calls[0].init.headers['X-CSRF-Token'], 'tok.1');
  assert.equal(calls[0].init.headers.Authorization, undefined);
  assert.equal(calls[0].init.credentials, 'same-origin');
  assert.equal(calls[1].init.headers['X-CSRF-Token'], undefined);
});

test('застарілий CSRF-токен оновлюється один раз і запит повторюється', async () => {
  const calls = [];
  globalThis.fetch = fakeFetch([
    { status: 403, body: { detail: 'CSRF', code: 'csrf_token' } },
    { status: 200, body: { authenticated: true } },
    { status: 403, body: { detail: 'CSRF', code: 'csrf_token' } },
  ], calls);
  await assert.rejects(client.api('/auth/logout', { method: 'POST' }), (e) => e.status === 403);
  assert.deepEqual(calls.map((c) => c.url), ['/api/auth/logout', '/api/auth/session', '/api/auth/logout']);
});

test('401 після входу завершує сесію в інтерфейсі; 401 для гостя — ні', async () => {
  const events = [];
  window.dispatchEvent = (e) => events.push(e.type);
  globalThis.CustomEvent = class { constructor(type) { this.type = type; } };
  globalThis.fetch = fakeFetch([{ status: 401, body: {} }, { status: 401, body: {} }], []);
  await assert.rejects(client.api('/me'));
  assert.deepEqual(events, []);
  session.markSignedIn(true);
  await assert.rejects(client.api('/me'));
  assert.deepEqual(events, ['linkup:session-expired']);
  assert.equal(session.isSignedIn(), false);
});
