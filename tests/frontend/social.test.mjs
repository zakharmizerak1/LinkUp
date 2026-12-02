// Модель анкети, профілю й соціальних функцій та розпізнавання ще не підключених маршрутів.
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  STEPS, VISIBILITY, emptyProfile, profileFromServer, toProfilePayload,
  ageOn, validateStep, peopleParams, relationTo, splitFriendships, nearbyParams, supportsDistance, formatDistance,
} from '../../app/static/js/core/social-model.js';
import { toApiError, isRouteMissing } from '../../app/static/js/api/errors.js';

const PROFILE_KEYS = ['name', 'bio', 'birth_date', 'gender', 'photo_key', 'interest_ids', 'goal_ids', 'preferred_category_ids', 'preferences', 'visibility'];
const PREF_KEYS = ['district_id', 'age_min', 'age_max', 'group_min', 'group_max', 'time_from', 'time_to', 'budget_max', 'activity_format'];

test('анкета має сім кроків, останній — акаунт', () => {
  assert.equal(STEPS.length, 7);
  assert.equal(STEPS.at(-1).id, 'account');
  assert.equal(new Set(STEPS.map((s) => s.id)).size, 7);
});

test('приватність за замовчуванням збігається із сервером: відкриті лише інтереси', () => {
  const v = emptyProfile().visibility;
  assert.deepEqual(Object.keys(v).sort(), VISIBILITY.map((x) => x.key).sort());
  assert.deepEqual(Object.entries(v).filter(([, on]) => on).map(([k]) => k), ['show_interests']);
});

test('payload відповідає ProfileUpdate (extra=forbid): лише відомі поля й нормалізовані значення', () => {
  const m = emptyProfile();
  Object.assign(m, { name: '  Олена ', bio: ' Люблю гори ', birth_date: '2000-05-01', gender: ' ', city: 'Львів', interest_ids: [3, 3, 1, 0, 'x'], goal_ids: [2], preferred_category_ids: [{ id: 4 }] });
  Object.assign(m.preferences, { age_min: '20', age_max: '', group_min: 2, time_from: '18:30', time_to: '22:00:00', budget_max: '150.555', activity_format: 'offline', district_id: '5' });
  m.visibility.show_age = 1;
  const p = toProfilePayload(m);
  assert.deepEqual(Object.keys(p).sort(), [...PROFILE_KEYS].sort());
  assert.deepEqual(Object.keys(p.preferences).sort(), [...PREF_KEYS].sort());
  assert.equal(p.name, 'Олена');
  assert.equal(p.gender, null);
  assert.deepEqual(p.interest_ids, [3, 1]);
  assert.deepEqual(p.preferred_category_ids, [4]);
  assert.deepEqual(p.preferences, { district_id: 5, age_min: 20, age_max: null, group_min: 2, group_max: null, time_from: '18:30', time_to: '22:00', budget_max: 150.56, activity_format: 'offline' });
  assert.equal(p.visibility.show_age, true);
  assert.ok(!('city' in p), 'city не входить у ProfileUpdate');
});


test('профіль зі старої відповіді /api/me і з розширеної', () => {
  const legacy = profileFromServer({ id: 1, name: 'Іра', email: 'i@example.test', city: 'Львів', bio: '', role: 'user', interests: [{ id: 2, name: 'Спорт' }] });
  assert.deepEqual(legacy.interest_ids, [2]);
  const extended = { name: 'Іра', bio: '', birth_date: '1999-01-02', gender: 'female', interest_ids: [1], goal_ids: [3], preferred_category_ids: [], preferences: { age_min: 20 }, visibility: { show_age: true }, onboarding_completed: true };
  const m = profileFromServer(extended);
  assert.equal(m.preferences.age_min, 20);
  assert.equal(m.preferences.age_max, null);
  assert.equal(m.visibility.show_age, true);
  assert.equal(m.visibility.show_interests, true);
  assert.equal(m.onboarding_completed, true);
});

test('вік у повних роках: день до дня народження, сам день і 29 лютого', () => {
  const day = (s) => { const [y, mo, d] = s.split('-').map(Number); return new Date(y, mo - 1, d); };
  assert.equal(ageOn('2000-06-15', day('2025-06-14')), 24);
  assert.equal(ageOn('2000-06-15', day('2025-06-15')), 25);
  assert.equal(ageOn('2004-02-29', day('2025-02-28')), 20);
  assert.equal(ageOn('2004-02-29', day('2025-03-01')), 21);
  assert.equal(ageOn('2030-01-01', day('2025-01-01')), null);
  assert.equal(ageOn('не дата'), null);
});

test('перевірка кроків: обовʼязкові поля, майбутня дата й невалідні діапазони', () => {
  const today = new Date(2026, 11, 1);
  const m = emptyProfile();
  assert.deepEqual(Object.keys(validateStep('about', m, { today })).sort(), ['birth_date', 'name']);
  Object.assign(m, { name: 'Олег', birth_date: '2027-01-01' });
  assert.match(validateStep('about', m, { today }).birth_date, /майбутньому/);
  m.birth_date = '2000-01-01';
  assert.deepEqual(validateStep('about', m, { today }), {});
  Object.assign(m.preferences, { age_min: 30, age_max: 20, group_min: '5', group_max: '3' });
  assert.deepEqual(Object.keys(validateStep('company', m)).sort(), ['age_max', 'group_max']);
  Object.assign(m.preferences, { age_min: 20, age_max: 30, group_min: 3, group_max: 5, time_from: '22:00', time_to: null, budget_max: -1 });
  assert.deepEqual(validateStep('company', m), {});
  assert.deepEqual(Object.keys(validateStep('schedule', m)).sort(), ['budget_max', 'time_to']);
  m.preferences.time_to = '02:00';
  m.preferences.budget_max = '';
  assert.deepEqual(validateStep('schedule', m), {}, 'інтервал через північ дозволено');
  assert.deepEqual(validateStep('goals', m), {});
});

test('параметри пошуку людей: повтор ключів для списків, без порожніх фільтрів', () => {
  const p = peopleParams({ q: '  Ан ', age_min: '18', age_max: '', district_id: '3', interest_ids: [1, 2], goal_ids: [], category_ids: [5], at_time: '19:30', budget: '0', activity_format: 'online', group_size: 'abc' }, 40);
  assert.equal(p.get('q'), 'Ан');
  assert.equal(p.get('age_min'), '18');
  assert.equal(p.has('age_max'), false);
  assert.deepEqual(p.getAll('interest_ids'), ['1', '2']);
  assert.equal(p.has('goal_ids'), false);
  assert.deepEqual(p.getAll('category_ids'), ['5']);
  assert.equal(p.get('budget'), '0');
  assert.equal(p.has('group_size'), false);
  assert.equal(p.get('limit'), '20');
  assert.equal(p.get('offset'), '40');
  assert.equal(peopleParams({ q: 'x'.repeat(300) }).get('q').length, 100);
});

test('стан стосунків і вкладки друзів', () => {
  const friendships = [
    { user_id: 1, status: 'accepted', outgoing: true },
    { user_id: 2, status: 'pending', outgoing: true },
    { user_id: 3, status: 'pending', outgoing: false },
  ];
  const blocks = [{ user_id: 4 }, { user_id: 1 }];
  assert.equal(relationTo(1, { friendships, blocks }), 'blocked', 'блок важливіший за дружбу');
  assert.equal(relationTo(1, { friendships }), 'friends');
  assert.equal(relationTo(2, { friendships }), 'outgoing');
  assert.equal(relationTo(3, { friendships }), 'incoming');
  assert.equal(relationTo(9, { friendships }), 'none');
  const tabs = splitFriendships(friendships);
  assert.deepEqual([tabs.friends, tabs.outgoing, tabs.incoming].map((t) => t.map((f) => f.user_id)), [[1], [2], [3]]);
});

test('радіусний пошук: округлення центру, межі й визначення підтримки сервером', () => {
  const p = nearbyParams({ lat: 49.84197, lon: 24.03154, radius_km: '3' }, 20);
  assert.equal(p.get('sort'), 'distance');
  assert.equal(p.get('lat'), '49.842');
  assert.equal(p.get('lon'), '24.032');
  assert.equal(p.get('radius_km'), '3');
  assert.equal(p.get('offset'), '20');
  for (const bad of [{ lat: 91, lon: 0, radius_km: 1 }, { lat: 0, lon: 181, radius_km: 1 }, { lat: 0, lon: 0, radius_km: 0 }, { lat: 0, lon: 0, radius_km: 51 }, { lat: '', lon: 0, radius_km: 1 }, { lat: 'x', lon: 0, radius_km: 1 }]) {
    assert.equal(nearbyParams(bad), null, JSON.stringify(bad));
  }
  assert.equal(supportsDistance([{ id: 1, distance_km: 0.4 }]), true);
  assert.equal(supportsDistance([{ id: 1, title: 'без відстані' }]), false, 'сервер проігнорував параметри');
  assert.equal(supportsDistance([]), false);
  assert.equal(formatDistance(0.43), '430 м');
  assert.equal(formatDistance(0.001), '10 м');
  assert.equal(formatDistance(2.345), '2,3 км');
  assert.equal(formatDistance(12.6), '13 км');
  assert.equal(formatDistance(undefined), '');
});

test('непідключений маршрут відрізняється від справжнього 404', () => {
  assert.equal(isRouteMissing(404, { detail: 'Not Found' }), true);
  assert.equal(isRouteMissing(405, { detail: 'Method Not Allowed' }), true);
  assert.equal(isRouteMissing(404, { detail: 'Користувача не знайдено' }), false);
  const missing = toApiError(404, { detail: 'Not Found' });
  assert.equal(missing.kind, 'unavailable');
  assert.match(missing.message, /підключається/);
  const real = toApiError(404, { detail: 'Користувача не знайдено' });
  assert.equal(real.kind, 'not_found');
  assert.equal(real.message, 'Користувача не знайдено');
  assert.equal(toApiError(409, { detail: 'Запит уже надіслано' }).kind, 'conflict');
});

test('карта: точки лише з дозволеними координатами й локальна проєкція в км', async () => {
  const { mappable, project, mapViewBox, LVIV_CENTER } = await import('../../app/static/js/core/social-model.js');
  const items = [
    { id: 1, latitude: 49.8419, longitude: 24.0315 },
    { id: 2, latitude: null, longitude: null },
    { id: 3 },
    { id: 4, latitude: 49.8509, longitude: 24.0315 },
  ];
  assert.deepEqual(mappable(items).map((a) => a.id), [1, 4], 'план без координат від сервера не стає маркером');
  const origin = project(items[0], LVIV_CENTER);
  assert.ok(Math.abs(origin.x) < 1e-9 && Math.abs(origin.y) < 1e-9);
  const north = project(items[3], LVIV_CENTER);
  assert.ok(Math.abs(north.y + 0.995) < 0.01, 'на ~1 км північніше — y відʼємний');
  const box = mapViewBox([north], 3);
  assert.deepEqual(box, { x: -4, y: -4, size: 8 });
  assert.deepEqual(mapViewBox([], 0), { x: -3, y: -3, size: 6 });
});

test('сповіщення, рейтинг і переходи статусу скарги', async () => {
  const { notificationText, ratingSummary, REPORT_NEXT } = await import('../../app/static/js/core/social-model.js');
  assert.equal(notificationText('friend_requested', 'Олена'), 'Олена хоче додати тебе в друзі');
  assert.equal(notificationText('direct_message', null), 'Користувач надіслав(-ла) особисте повідомлення', 'недоступний профіль — без імені');
  assert.equal(notificationText('щось_нове', 'Олена'), 'Нова подія');
  assert.equal(ratingSummary({ average_rating: 4.5, review_count: 2 }), '4,5 · 2 відгуки');
  assert.equal(ratingSummary({ average_rating: 5, review_count: 11 }), '5,0 · 11 відгуків');
  assert.equal(ratingSummary({ average_rating: 3, review_count: 1 }), '3,0 · 1 відгук');
  assert.equal(ratingSummary({ average_rating: null, review_count: 0 }), null, 'без оцінок рейтинг не вигадується');
  assert.deepEqual(REPORT_NEXT.open, ['in_review']);
  assert.deepEqual(REPORT_NEXT.in_review, ['resolved', 'dismissed']);
  assert.deepEqual(REPORT_NEXT.resolved, []);
});

test('пошук людей: мінімальний збіг лише в межах 1–100', async () => {
  const { peopleParams } = await import('../../app/static/js/core/social-model.js');
  assert.equal(peopleParams({ min_match: '50' }).get('min_match'), '50');
  assert.equal(peopleParams({ min_match: '0' }).has('min_match'), false);
  assert.equal(peopleParams({ min_match: '150' }).has('min_match'), false);
  assert.equal(peopleParams({ min_match: '' }).has('min_match'), false);
});
