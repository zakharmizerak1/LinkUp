// Frontend-тести безпечної обробки помилок API та URL (SEC-012, XSS, відкрите перенаправлення).
// Запуск: node --test tests/frontend
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { toApiError, STATUS_MESSAGES } from '../../app/static/js/api/errors.js';
import { safeUrl, safeNextPath, positiveInt, takeFragmentToken } from '../../app/static/js/core/url.js';

const headers = (map) => ({ get: (k) => map[k] ?? null });

test('422 від Pydantic → повідомлення по полях, без значення input (пароль не відображається)', () => {
  const body = { detail: [
    { type: 'string_too_short', loc: ['body', 'password'], msg: 'String should have at least 10 characters', input: 'Secr3t!', ctx: { min_length: 10 } },
    { type: 'value_error', loc: ['body', 'email'], msg: 'Value error, Введи коректну email-адресу', input: 'a@b' },
    { type: 'missing', loc: ['body', 'name'], msg: 'Field required', input: {} },
  ] };
  const error = toApiError(422, body);
  assert.equal(error.status, 422);
  assert.equal(error.kind, 'validation');
  assert.equal(error.message, STATUS_MESSAGES[422]);
  assert.equal(error.fields.password, 'Мінімум 10 символів.');
  assert.equal(error.fields.email, 'Введи коректну email-адресу');
  assert.equal(error.fields.name, 'Заповни це поле.');
  const serialized = JSON.stringify({ message: error.message, fields: error.fields });
  assert.ok(!serialized.includes('Secr3t!'));
  assert.ok(!serialized.includes('[object Object]'));
});

test('рядкове повідомлення сервера українською зберігається, англомовне технічне — замінюється', () => {
  assert.equal(toApiError(409, { detail: 'Вільних місць немає' }).message, 'Вільних місць немає');
  assert.equal(toApiError(403, { detail: 'Forbidden' }).message, STATUS_MESSAGES[403]);
  assert.equal(toApiError(404, {}).kind, 'not_found');
});

test('500 ніколи не показує деталей сервера', () => {
  const error = toApiError(500, { detail: 'Помилка: psycopg.errors.UniqueViolation users_email_key' });
  assert.equal(error.message, STATUS_MESSAGES[500]);
  assert.equal(toApiError(502, {}).kind, 'server');
});

test('429 з Retry-After', () => {
  const error = toApiError(429, { detail: 'Забагато спроб' }, headers({ 'Retry-After': '120' }));
  assert.equal(error.kind, 'rate_limited');
  assert.equal(error.retryAfter, 120);
  assert.match(error.message, /2 хв/);
});

test('майбутній формат помилок { detail, fields } підтримується', () => {
  const error = toApiError(422, { detail: 'Перевір поля форми', fields: { email: 'Невірний email', evil: 42 } });
  assert.deepEqual(error.fields, { email: 'Невірний email' });
});

test('safeUrl пропускає лише відносні шляхи та http(s)', () => {
  assert.equal(safeUrl('/explore?activity=1'), '/explore?activity=1');
  assert.equal(safeUrl('https://example.org/a'), 'https://example.org/a');
  for (const bad of ['javascript:alert(1)', ' JaVaScRiPt:alert(1)', 'data:text/html,<script>', 'vbscript:x', 'java\tscript:alert(1)', '', null, 42]) {
    assert.equal(safeUrl(bad), null, String(bad));
  }
});

test('safeNextPath захищає від відкритого перенаправлення', () => {
  assert.equal(safeNextPath('/explore?activity=3'), '/explore?activity=3');
  for (const bad of ['//evil.example', 'https://evil.example', '/\\evil.example', 'javascript:alert(1)', '/api/admin/users', '/static/x.js', '', undefined]) {
    assert.equal(safeNextPath(bad), '/', String(bad));
  }
});

test('positiveInt приймає лише додатні цілі ID', () => {
  assert.equal(positiveInt('12'), 12);
  for (const bad of ['0', '-1', '1.5', '1e3', '12abc', '<b>', '9999999999']) assert.equal(positiveInt(bad), null, bad);
});

test('токен листа береться лише з фрагмента й одразу зникає з адреси', () => {
  const calls = [];
  const hist = { state: null, replaceState: (...args) => calls.push(args) };
  const token = 'A'.repeat(43);
  assert.equal(takeFragmentToken({ hash: `#token=${token}`, pathname: '/reset-password', search: '' }, hist), token);
  assert.deepEqual(calls, [[null, '', '/reset-password']]);
  assert.equal(takeFragmentToken({ hash: '#token=<script>', pathname: '/verify-email', search: '' }, hist), '');
  assert.equal(takeFragmentToken({ hash: '', pathname: '/verify-email', search: '?token=x' }, hist), '');
});

test('стабільний код помилки сервера доступний frontend, сміття відкидається', () => {
  assert.equal(toApiError(403, { detail: 'Підтвердь email', code: 'email_unverified' }).code, 'email_unverified');
  assert.equal(toApiError(400, { detail: 'x', code: '<img onerror=1>' }).code, null);
});
