// Інтеграція з API Codex: пагінація, прямі адреси планів, повідомлення 429.
import test from 'node:test';
import assert from 'node:assert/strict';
import { pageParams, readPage, PAGE_SIZE } from '../../app/static/js/api/pagination.js';
import { route, routePattern, fallback, matchRoute } from '../../app/static/js/core/router.js';
import { toApiError } from '../../app/static/js/api/errors.js';

const headers = (map) => ({ get: (name) => map[name] ?? null });

test('pageParams зберігає фільтри й додає limit/offset', () => {
  const params = pageParams(new URLSearchParams({ q: 'кіно', spots: 'true' }), 40);
  assert.equal(params.get('q'), 'кіно');
  assert.equal(params.get('spots'), 'true');
  assert.equal(params.get('limit'), String(PAGE_SIZE));
  assert.equal(params.get('offset'), '40');
  assert.equal(pageParams(null, -5).get('offset'), '0');
  assert.equal(pageParams(null, 'x').get('offset'), '0');
});

test('readPage читає Page<T> і старий масив', () => {
  assert.deepEqual(readPage({ items: [1, 2], next_offset: 20 }), { items: [1, 2], next: 20 });
  assert.deepEqual(readPage({ items: [1], next_offset: null }), { items: [1], next: null });
  assert.deepEqual(readPage([3]), { items: [3], next: null });
  // Сміття від сервера не вмикає нескінченне «Показати ще».
  assert.deepEqual(readPage({ items: 'x', next_offset: '20' }), { items: [], next: null });
  assert.deepEqual(readPage(null), { items: [], next: null });
});

test('пряма адреса плану /activities/{id} має параметр і суворий формат', () => {
  const plan = { title: 'План' };
  const missing = { title: '404' };
  route('/explore', { title: 'Плани' });
  routePattern(/^\/activities\/(?<id>[1-9]\d{0,9})$/, plan);
  fallback(missing);
  assert.equal(matchRoute('/activities/42').definition, plan);
  assert.equal(matchRoute('/activities/42').params.id, '42');
  for (const bad of ['/activities/0', '/activities/-1', '/activities/abc', '/activities/1/x', '/activities/12345678901', '/activities/']) {
    assert.equal(matchRoute(bad).definition, missing, bad);
  }
  assert.equal(matchRoute('/explore').definition.title, 'Плани');
});

test('429 показує очікування в секундах або хвилинах', () => {
  assert.match(toApiError(429, {}, headers({ 'Retry-After': '30' })).message, /30 с/);
  assert.match(toApiError(429, {}, headers({ 'Retry-After': '600' })).message, /10 хв/);
  const error = toApiError(429, {}, headers({ 'Retry-After': '5' }));
  assert.equal(error.kind, 'rate_limited');
  assert.equal(error.retryAfter, 5);
});

test('422 з параметрів сторінки не показує значення поля', () => {
  const error = toApiError(422, { detail: [{ loc: ['query', 'limit'], msg: 'Input should be less than or equal to 50', type: 'less_than_equal', input: '999', ctx: { le: 50 } }] });
  assert.equal(error.fields.limit, 'Значення має бути не більше 50.');
  assert.ok(!JSON.stringify(error).includes('999'));
});
