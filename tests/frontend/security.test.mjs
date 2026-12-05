// Frontend-тести безпеки: клієнт API (CSRF, помилки), безпечні URL, відсутність небезпечних DOM-API.
// Запуск: node --test tests/frontend
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

globalThis.window = new EventTarget();
const { api, setCsrfToken, query, ApiError } = await import('../../app/static/js/api.js');
const { safeUrl, safeNextPath } = await import('../../app/static/js/core/url.js');

/** Підміняє fetch і повертає список зроблених запитів. */
function mockFetch(status, body) {
  const calls = [];
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options });
    return new Response(status === 204 ? null : JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
  };
  return calls;
}

test('CSRF-токен додається лише до запитів, що змінюють дані', async () => {
  setCsrfToken('token-123');
  const calls = mockFetch(200, { ok: true });
  await api('/activities');
  await api('/activities', { method: 'POST', body: { title: 'Біг' } });
  assert.equal(calls[0].options.headers['X-CSRF-Token'], undefined);
  assert.equal(calls[1].options.headers['X-CSRF-Token'], 'token-123');
  assert.equal(calls[1].options.body, '{"title":"Біг"}');
  assert.equal(calls[1].options.credentials, 'same-origin');
  setCsrfToken(null);
});

test('помилка сервера стає ApiError з українським текстом і полями форми', async () => {
  mockFetch(422, { detail: 'Перевір поля форми', fields: { email: 'Введи коректний email' } });
  await assert.rejects(api('/auth/register', { method: 'POST', body: {} }), (error) => {
    assert.ok(error instanceof ApiError);
    assert.equal(error.status, 422);
    assert.equal(error.fields.email, 'Введи коректний email');
    return true;
  });
});

test('500 без detail показує загальне повідомлення, а 204 повертає null', async () => {
  mockFetch(500, null);
  await assert.rejects(api('/x'), /Сталася помилка/);
  mockFetch(204);
  assert.equal(await api('/x', { method: 'DELETE' }), null);
});

test('401 повідомляє застосунок про завершену сесію', async () => {
  let fired = false;
  window.addEventListener('linkup:signed-out', () => { fired = true; }, { once: true });
  mockFetch(401, { detail: 'Потрібно увійти' });
  await assert.rejects(api('/me'));
  assert.ok(fired);
});

test('query пропускає порожні значення й повторює масиви', () => {
  assert.equal(query({ q: 'кіно', district_id: '', interest_id: [1, 2] }), '?q=%D0%BA%D1%96%D0%BD%D0%BE&interest_id=1&interest_id=2');
  assert.equal(query({ q: '' }), '');
});

test('safeUrl пропускає лише відносні шляхи та http(s)', () => {
  assert.equal(safeUrl('/explore?q=1'), '/explore?q=1');
  assert.equal(safeUrl('https://example.org/a'), 'https://example.org/a');
  for (const bad of ['javascript:alert(1)', 'data:text/html,x', 'vbscript:x']) {
    assert.equal(safeUrl(bad), null, String(bad));
  }
});

test('safeNextPath захищає від відкритого перенаправлення', () => {
  assert.equal(safeNextPath('/activities/3'), '/activities/3');
  for (const bad of ['https://evil.example', '//evil.example', 'javascript:alert(1)', '/api/me']) {
    assert.equal(safeNextPath(bad), '/', String(bad));
  }
});

test('frontend не використовує innerHTML, outerHTML, insertAdjacentHTML, document.write та eval', () => {
  const root = fileURLToPath(new URL('../../app/static/js', import.meta.url));
  const files = [];
  const walk = (dir) => { for (const name of readdirSync(dir)) { const p = join(dir, name); if (statSync(p).isDirectory()) walk(p); else if (p.endsWith('.js')) files.push(p); } };
  walk(root);
  assert.ok(files.length > 10);
  for (const file of files) {
    const source = readFileSync(file, 'utf8');
    assert.doesNotMatch(source, /\.(innerHTML|outerHTML)\s*=|insertAdjacentHTML|document\.write|\beval\(|new Function\(/, file);
  }
});
