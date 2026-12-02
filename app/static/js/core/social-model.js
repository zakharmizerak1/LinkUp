// Чиста модель анкети, профілю й соціальних списків (без DOM) — тестується через `node --test`.
// Форма payload відповідає `ProfileUpdate` (app/profiles.py, API_CONTRACTS «Соціальний пакет і геопошук»).
// Коди статі й формату погоджені з backend: gender — female|male|other, activity_format — offline|online|mixed.

export const GENDERS = [
  { value: 'female', label: 'Жінка' },
  { value: 'male', label: 'Чоловік' },
  { value: 'other', label: 'Інше' },
];
export const FORMATS = [
  { value: 'offline', label: 'Наживо' },
  { value: 'online', label: 'Онлайн' },
  { value: 'mixed', label: 'Як вийде' },
];
/** Прапорці видимості профілю (`ProfileVisibility`) з поясненнями. Типові значення — як на сервері. */
export const VISIBILITY = [
  { key: 'show_age', label: 'Вік', hint: 'Показуємо лише повні роки, не дату народження.', default: false },
  { key: 'show_gender', label: 'Стать', default: false },
  { key: 'show_district', label: 'Район', default: false },
  { key: 'show_interests', label: 'Інтереси', default: true },
  { key: 'show_goals', label: 'Цілі', default: false },
  { key: 'show_preferences', label: 'Уподобання', hint: 'Без цього тебе не знайдуть за розміром групи, часом, бюджетом чи форматом.', default: false },
  { key: 'show_history', label: 'Історія планів', default: false },
  { key: 'show_photos', label: 'Фото', default: false },
];

/** Сім кроків анкети (FR-007). Крок `account` — лише для гостя. */
export const STEPS = [
  { id: 'about', title: 'Про тебе' },
  { id: 'goals', title: 'Навіщо тобі LinkUp' },
  { id: 'interests', title: 'Інтереси' },
  { id: 'company', title: 'Яка компанія' },
  { id: 'schedule', title: 'Коли й де' },
  { id: 'profile', title: 'Профіль і приватність' },
  { id: 'account', title: 'Акаунт' },
];

const defaultVisibility = () => Object.fromEntries(VISIBILITY.map((v) => [v.key, v.default]));
const defaultPreferences = () => ({
  district_id: null, age_min: null, age_max: null, group_min: null, group_max: null,
  time_from: null, time_to: null, budget_max: null, activity_format: null,
});

export function emptyProfile() {
  return {
    name: '', bio: '', city: '', birth_date: null, gender: null, photo_key: null,
    interest_ids: [], goal_ids: [], preferred_category_ids: [],
    preferences: defaultPreferences(), visibility: defaultVisibility(), onboarding_completed: false,
  };
}

const ids = (list) => (Array.isArray(list)
  ? list.map((x) => (x && typeof x === 'object' ? x.id : x)).filter((x) => Number.isInteger(x) && x > 0)
  : []);

/**
 * Модель з відповіді GET /api/me (User + OwnerProfile). Для відсутніх полів — типові значення;
 * якщо немає `interest_ids`, інтереси беруться зі старого `interests: [{id,name}]`.
 */
export function profileFromServer(me = {}) {
  const base = emptyProfile();
  return {
    ...base,
    name: me.name ?? '', bio: me.bio ?? '', city: me.city ?? '',
    birth_date: me.birth_date ?? null, gender: me.gender ?? null, photo_key: me.photo_key ?? null,
    interest_ids: me.interest_ids ? ids(me.interest_ids) : ids(me.interests),
    goal_ids: ids(me.goal_ids), preferred_category_ids: ids(me.preferred_category_ids),
    preferences: { ...base.preferences, ...(me.preferences || {}) },
    visibility: { ...base.visibility, ...(me.visibility || {}) },
    onboarding_completed: Boolean(me.onboarding_completed),
  };
}


const intOrNull = (v) => (v === '' || v === null || v === undefined || !Number.isFinite(Number(v)) ? null : Math.trunc(Number(v)));
const timeOrNull = (v) => (typeof v === 'string' && /^\d{2}:\d{2}(:\d{2})?$/.test(v) ? v.slice(0, 5) : null);
const textOrNull = (v) => (typeof v === 'string' && v.trim() ? v.trim() : null);
const isBlank = (v) => v === '' || v === null || v === undefined;

/** Payload для PUT /api/me/onboarding (`ProfileUpdate`, extra=forbid): лише відомі поля. */
export function toProfilePayload(m) {
  const p = m.preferences || {};
  const budget = isBlank(p.budget_max) ? null : Number(p.budget_max);
  return {
    name: String(m.name || '').trim(),
    bio: String(m.bio || '').trim(),
    birth_date: textOrNull(m.birth_date),
    gender: textOrNull(m.gender),
    photo_key: m.photo_key || null,
    interest_ids: [...new Set(ids(m.interest_ids))],
    goal_ids: [...new Set(ids(m.goal_ids))],
    preferred_category_ids: [...new Set(ids(m.preferred_category_ids))],
    preferences: {
      district_id: intOrNull(p.district_id), age_min: intOrNull(p.age_min), age_max: intOrNull(p.age_max),
      group_min: intOrNull(p.group_min), group_max: intOrNull(p.group_max),
      time_from: timeOrNull(p.time_from), time_to: timeOrNull(p.time_to),
      budget_max: Number.isFinite(budget) && budget >= 0 ? Math.round(budget * 100) / 100 : null,
      activity_format: textOrNull(p.activity_format),
    },
    visibility: Object.fromEntries(VISIBILITY.map((v) => [v.key, Boolean(m.visibility?.[v.key])])),
  };
}


/** Повні роки на дату `today`; 29.02 у невисокосний рік рахується з 1 березня, як на сервері. */
export function ageOn(birthDate, today = new Date()) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(birthDate || '');
  if (!m) return null;
  const [y, mo, d] = [Number(m[1]), Number(m[2]), Number(m[3])];
  const ty = today.getFullYear(); const tm = today.getMonth() + 1; const td = today.getDate();
  let age = ty - y;
  if (tm < mo || (tm === mo && td < d)) age -= 1;
  return age >= 0 ? age : null;
}

export const isoDate = (date) => `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;

/**
 * Клієнтська перевірка кроку (для зручності; остаточна — на сервері). Повертає { поле: повідомлення }.
 * Ключі збігаються з атрибутом name у формі, щоб помилка показувалась біля поля.
 */
export function validateStep(stepId, m, { today = new Date() } = {}) {
  const errors = {};
  const p = m.preferences || {};
  const range = (lo, hi, field, msg) => {
    if (!isBlank(lo) && !isBlank(hi) && Number(lo) > Number(hi)) errors[field] = msg;
  };
  if (stepId === 'about') {
    const name = String(m.name || '').trim();
    if (name.length < 2) errors.name = 'Імʼя — щонайменше 2 символи.';
    else if (name.length > 80) errors.name = 'Імʼя — не більше 80 символів.';
    if (!m.birth_date) errors.birth_date = 'Вкажи дату народження: вона потрібна для завершеної анкети.';
    else if (!/^\d{4}-\d{2}-\d{2}$/.test(m.birth_date) || m.birth_date > isoDate(today)) errors.birth_date = 'Дата народження не може бути в майбутньому.';
  }
  if (stepId === 'company') {
    range(p.age_min, p.age_max, 'age_max', 'Верхня межа віку має бути не меншою за нижню.');
    range(p.group_min, p.group_max, 'group_max', 'Найбільша група має бути не меншою за найменшу.');
  }
  if (stepId === 'schedule') {
    if (Boolean(p.time_from) !== Boolean(p.time_to)) errors.time_to = 'Вкажи обидві межі часу або жодної.';
    if (!isBlank(p.budget_max) && !(Number(p.budget_max) >= 0)) errors.budget_max = 'Бюджет не може бути відʼємним.';
  }
  if (stepId === 'profile' && String(m.bio || '').length > 1000) errors.bio = 'Максимум 1000 символів.';
  return errors;
}

/** Параметри GET /api/users. Масиви — повтором ключа (FastAPI list[int]); порожні фільтри не надсилаються. */
export function peopleParams(filters = {}, offset = 0, limit = 20) {
  const out = new URLSearchParams();
  const q = String(filters.q || '').trim().slice(0, 100);
  if (q) out.set('q', q);
  for (const key of ['age_min', 'age_max', 'district_id', 'group_size']) {
    const v = intOrNull(filters[key]);
    if (v !== null) out.set(key, String(v));
  }
  for (const key of ['interest_ids', 'goal_ids', 'category_ids']) for (const id of ids(filters[key])) out.append(key, String(id));
  const at = timeOrNull(filters.at_time);
  if (at) out.set('at_time', at);
  if (!isBlank(filters.budget) && Number(filters.budget) >= 0) out.set('budget', String(Number(filters.budget)));
  const match = intOrNull(filters.min_match);
  if (match !== null && match >= 1 && match <= 100) out.set('min_match', String(match));
  const format = textOrNull(filters.activity_format);
  if (format) out.set('activity_format', format);
  out.set('limit', String(limit));
  out.set('offset', String(Math.max(0, Math.trunc(Number(offset)) || 0)));
  return out;
}

/** Стан стосунків з людиною за списками GET /api/friendships і GET /api/me/blocks. */
export function relationTo(userId, { friendships = [], blocks = [] } = {}) {
  if (blocks.some((b) => b.user_id === userId)) return 'blocked';
  const f = friendships.find((x) => x.user_id === userId);
  if (!f) return 'none';
  if (f.status === 'accepted') return 'friends';
  if (f.status === 'pending') return f.outgoing ? 'outgoing' : 'incoming';
  return 'none';
}

/** Розкладає GET /api/friendships на вкладки. */
export function splitFriendships(items = []) {
  return {
    friends: items.filter((f) => f.status === 'accepted'),
    incoming: items.filter((f) => f.status === 'pending' && !f.outgoing),
    outgoing: items.filter((f) => f.status === 'pending' && f.outgoing),
  };
}

export const LVIV_CENTER = { lat: 49.8419, lon: 24.0315 };
export const RADIUS_STEPS = [1, 2, 3, 5, 10, 20];

/**
 * Параметри радіусного пошуку. Координати округлюються до ~100 м (3 знаки): точна позиція людини
 * не потрібна каталогу й не повинна потрапляти в журнали. null — некоректний центр чи радіус.
 */
export function nearbyParams({ lat, lon, radius_km }, offset = 0, limit = 20) {
  if ([lat, lon, radius_km].some(isBlank)) return null;
  const la = Number(lat); const lo = Number(lon); const r = Number(radius_km);
  if (!Number.isFinite(la) || !Number.isFinite(lo) || la < -90 || la > 90 || lo < -180 || lo > 180) return null;
  if (!Number.isFinite(r) || r <= 0 || r > 50) return null;
  const out = new URLSearchParams({ sort: 'distance', lat: la.toFixed(3), lon: lo.toFixed(3), radius_km: String(r) });
  out.set('limit', String(limit));
  out.set('offset', String(Math.max(0, Math.trunc(Number(offset)) || 0)));
  return out;
}

/** Чи підтримує сервер радіусний пошук: кожен елемент має `distance_km` (інакше параметри проігноровано). */
export const supportsDistance = (items) => Array.isArray(items) && items.length > 0 && items.every((i) => typeof i?.distance_km === 'number');

export function formatDistance(km) {
  if (typeof km !== 'number' || !Number.isFinite(km) || km < 0) return '';
  if (km < 1) return `${Math.max(10, Math.round(km * 100) * 10)} м`;
  return `${km.toFixed(km < 10 ? 1 : 0).replace('.', ',')} км`;
}

// ---- Карта: локальна рівнопроміжна проєкція навколо центру (км), без зовнішніх тайлів ----
const KM_PER_DEG_LAT = 110.574;
const kmPerDegLon = (lat) => 111.320 * Math.cos((lat * Math.PI) / 180);

/** Лише плани з координатами, які сервер віддав цьому користувачеві (`details_visible` або власні). */
export const mappable = (items = []) => items.filter((a) => Number.isFinite(a?.latitude) && Number.isFinite(a?.longitude));

/** Переводить широту/довготу в км відносно центру: x — схід, y — південь (вниз, як у SVG). */
export function project({ latitude, longitude }, center = LVIV_CENTER) {
  return {
    x: (longitude - center.lon) * kmPerDegLon(center.lat),
    y: -(latitude - center.lat) * KM_PER_DEG_LAT,
  };
}

/** Квадратне вікно перегляду (км), що вміщує всі точки, радіус пошуку й поле 1 км. */
export function mapViewBox(points = [], radiusKm = 0) {
  let extent = Math.max(2, Number(radiusKm) || 0);
  for (const p of points) extent = Math.max(extent, Math.abs(p.x), Math.abs(p.y));
  const half = Math.ceil(extent + 1);
  return { x: -half, y: -half, size: half * 2 };
}

// ---- Сповіщення: тексти за типом події (app/notifications.py). Імʼя — лише якщо профіль доступний. ----
const NOTIFICATION_TEXT = {
  join_requested: (a) => `${a} хоче приєднатися до твого плану`,
  join_accepted: () => 'Твою заявку прийнято',
  join_rejected: () => 'Твою заявку відхилено',
  join_withdrawn: (a) => `${a} відкликав(-ла) заявку`,
  member_left: (a) => `${a} вийшов(-ла) з плану`,
  member_removed: () => 'Тебе виключено з плану',
  activity_updated: () => 'План, у якому ти береш участь, змінено',
  activity_cancelled: () => 'План скасовано',
  activity_completed: () => 'План завершено — можна залишити відгук',
  invited: (a) => `${a} запрошує тебе в план`,
  group_message: (a) => `${a} написав(-ла) в чаті плану`,
  direct_message: (a) => `${a} надіслав(-ла) особисте повідомлення`,
  friend_requested: (a) => `${a} хоче додати тебе в друзі`,
  friend_accepted: (a) => `${a} прийняв(-ла) запит у друзі`,
  friend_rejected: (a) => `${a} відхилив(-ла) запит у друзі`,
  friend_withdrawn: (a) => `${a} відкликав(-ла) запит у друзі`,
  friend_removed: (a) => `${a} прибрав(-ла) тебе з друзів`,
  review_received: () => 'Ти отримав(-ла) новий відгук',
};
export function notificationText(kind, actorName) {
  const fn = NOTIFICATION_TEXT[kind];
  const actor = actorName || 'Користувач';
  return fn ? fn(actor) : 'Нова подія';
}

// ---- Відгуки й рейтинги ----
/** Середня оцінка для показу: «4,5 · 2 відгуки»; null, якщо оцінок немає. */
export function ratingSummary({ average_rating: avg, review_count: n } = {}) {
  if (!Number.isFinite(avg) || !Number.isInteger(n) || n < 1) return null;
  const v = n % 100; const l = v % 10;
  const word = v > 10 && v < 20 ? 'відгуків' : l === 1 ? 'відгук' : l >= 2 && l <= 4 ? 'відгуки' : 'відгуків';
  return `${avg.toFixed(1).replace('.', ',')} · ${n} ${word}`;
}

export const REPORT_STATUS = { open: 'Нова', in_review: 'На розгляді', resolved: 'Вирішено', dismissed: 'Відхилено' };
/** Дозволені переходи статусу скарги в адмінці (сервер перевіряє те саме). */
export const REPORT_NEXT = { open: ['in_review'], in_review: ['resolved', 'dismissed'], resolved: [], dismissed: [] };
