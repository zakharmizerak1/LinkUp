// Frontend-тести відображення часу й форматування (SEC-017).
// Запуск: node --test tests/frontend
// Залежностей немає: вбудований тест-раннер Node і база часових зон ICU.
// Очікувані зміщення відповідають tzdata для Europe/Kyiv (зимовий час UTC+2, літній UTC+3).
// Якщо Україна скасує перехід на літній час і tzdata зміниться, оновіть літні кейси.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  parseApiDate, formatTime, kyivLocalToUtcIso, toKyivInputValue, kyivDayBoundsUtc,
  kyivOffsetMinutes, plural, count, dateStamp, requestStatus, initials,
} from '../../app/static/js/core/format.js';

test('рядок без зони з API трактується як UTC', () => {
  assert.equal(parseApiDate('2026-12-01T16:30:00').getTime(), Date.UTC(2026, 11, 1, 16, 30));
  assert.equal(parseApiDate('2026-12-01T16:30:00Z').getTime(), Date.UTC(2026, 11, 1, 16, 30));
  assert.equal(parseApiDate('2026-12-01T18:30:00+02:00').getTime(), Date.UTC(2026, 11, 1, 16, 30));
  assert.equal(parseApiDate('не дата'), null);
  assert.equal(parseApiDate(''), null);
  assert.equal(parseApiDate(undefined), null);
});

test('показ часу у Львові взимку й улітку', () => {
  assert.equal(kyivOffsetMinutes(new Date(Date.UTC(2026, 11, 1, 12))), 120);
  assert.equal(kyivOffsetMinutes(new Date(Date.UTC(2026, 6, 1, 12))), 180);
  assert.equal(formatTime('2026-12-01T16:30:00'), '18:30');
  assert.equal(formatTime('2026-07-01T15:30:00'), '18:30');
});

test('введений місцевий час конвертується в UTC без ручного зсуву', () => {
  assert.equal(kyivLocalToUtcIso('2026-12-01T18:30'), '2026-12-01T16:30:00Z');
  assert.equal(kyivLocalToUtcIso('2026-07-01T18:30'), '2026-07-01T15:30:00Z');
  assert.equal(kyivLocalToUtcIso('2027-01-01T00:15'), '2026-12-31T22:15:00Z');
  assert.equal(kyivLocalToUtcIso('сміття'), null);
});

test('конвертація туди й назад зберігає значення поля', () => {
  for (const value of ['2026-12-01T18:30', '2026-07-01T09:05', '2027-03-27T23:59', '2026-10-24T12:00', '2027-01-01T00:00']) {
    assert.equal(toKyivInputValue(kyivLocalToUtcIso(value)), value);
  }
});

test('перехід на літній час: неіснуючий 03:30 переноситься вперед', () => {
  // 28.03.2027 о 03:00 за Києвом годинник переводять на 04:00 (01:00 UTC).
  assert.equal(kyivLocalToUtcIso('2027-03-28T02:30'), '2027-03-28T00:30:00Z');
  assert.equal(kyivLocalToUtcIso('2027-03-28T03:30'), '2027-03-28T01:30:00Z');
  assert.equal(toKyivInputValue('2027-03-28T01:30:00Z'), '2027-03-28T04:30');
  assert.equal(kyivLocalToUtcIso('2027-03-28T04:30'), '2027-03-28T01:30:00Z');
});

test('перехід на зимовий час: неоднозначний 03:30 — раніший момент', () => {
  // 25.10.2026 о 04:00 за Києвом годинник переводять на 03:00 (01:00 UTC), тож 03:30 трапляється двічі.
  assert.equal(kyivLocalToUtcIso('2026-10-25T03:30'), '2026-10-25T00:30:00Z');
  assert.equal(kyivLocalToUtcIso('2026-10-25T05:00'), '2026-10-25T03:00:00Z');
  assert.equal(formatTime('2026-10-25T00:30:00'), '03:30');
  assert.equal(formatTime('2026-10-25T01:30:00'), '03:30');
});

test('межі дня для фільтрів', () => {
  assert.deepEqual(kyivDayBoundsUtc('2026-12-01'), { from: '2026-11-30T22:00:00Z', to: '2026-12-01T21:59:59Z' });
  assert.deepEqual(kyivDayBoundsUtc('2026-07-01'), { from: '2026-06-30T21:00:00Z', to: '2026-07-01T20:59:59Z' });
  assert.equal(kyivDayBoundsUtc('01.12.2026'), null);
});

test('штамп дати показує день за Києвом, а не за UTC', () => {
  // 31.12 22:30 UTC — це вже 1 січня за Києвом
  assert.equal(dateStamp('2026-12-31T22:30:00').day, '1');
});

test('українська множина', () => {
  const forms = ['план', 'плани', 'планів'];
  const cases = { 0: 'планів', 1: 'план', 2: 'плани', 4: 'плани', 5: 'планів', 11: 'планів', 12: 'планів', 14: 'планів', 21: 'план', 22: 'плани', 25: 'планів', 101: 'план', 111: 'планів' };
  for (const [n, expected] of Object.entries(cases)) assert.equal(plural(Number(n), forms), expected, `n=${n}`);
  assert.equal(count(4, ['вільне місце', 'вільні місця', 'вільних місць']), '4 вільні місця');
});

test('статуси й ініціали', () => {
  assert.equal(requestStatus('pending').label, 'Очікує рішення');
  assert.equal(requestStatus('withdrawn').label, 'Відкликано');
  assert.equal(requestStatus('<img src=x>').label, 'Невідомий стан');
  assert.equal(initials('  олена'), 'О');
  assert.equal(initials(''), '?');
});
