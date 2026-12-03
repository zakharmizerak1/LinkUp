// Обгортки лише для реально наявних маршрутів API (docs/API_CONTRACTS.md у гілці Codex, app/main.py).
// Нових кінцевих точок тут не вигадуємо: потреби оформлюються запитом у docs/security/CODEX_HANDOFF.md.

import { api } from './client.js';

const json = (method, body) => ({ method, body });

export const auth = {
  register: (data) => api('/auth/register', json('POST', data)),
  login: (data) => api('/auth/login', json('POST', data)),
  logout: () => api('/auth/logout', { method: 'POST' }),
  logoutAll: () => api('/auth/logout-all', { method: 'POST' }),
  /** Стан сесії без 401 для гостя; заодно оновлює CSRF-cookie. */
  session: () => api('/auth/session'),
  // FR-004/FR-006: відповіді на запити листів нейтральні (202), токени — лише з фрагмента адреси листа.
  resendVerification: (email) => api('/auth/verification', json('POST', { email })),
  verifyEmail: (token) => api('/auth/verify-email', json('POST', { token })),
  requestReset: (email) => api('/auth/password-reset', json('POST', { email })),
  confirmReset: (token, newPassword) => api('/auth/password-reset/confirm', json('POST', { token, new_password: newPassword })),
};

export const me = {
  get: () => api('/me'),
  update: (data) => api('/me', json('PUT', data)),
  changePassword: (data) => api('/me/password', json('POST', data)),
  /** Повна заміна профілю (`ProfileUpdate`) → OwnerProfile. */
  saveProfile: (data) => api('/me/profile', json('PUT', data)),
  /** Те саме з обовʼязковою датою народження; позначає анкету завершеною. */
  completeOnboarding: (data) => api('/me/onboarding', json('PUT', data)),
};

export const lookups = {
  categories: () => api('/categories'),
  interests: () => api('/interests'),
  districts: () => api('/districts'),
  goals: () => api('/goals'),
};

export const users = {
  get: (id) => api(`/users/${encodeURIComponent(id)}`, { key: `user-${id}` }),
  /** GET /api/users з фільтрами → Page<ProfileCard {id,name,bio,age,district_id}>. */
  search: (params) => api(`/users?${params}`, { key: 'people-search' }),
  /** FR-012: завершені плани людини (лише якщо вона відкрила історію). */
  history: (id, params) => api(withQuery(`/users/${encodeURIComponent(id)}/activities`, params)),
  /** Page<{id,name,common_interests: число,match_percent}>. */
  recommended: (params) => api(`/recommendations/users${params?.toString() ? `?${params}` : ''}`),
};

// Соціальний пакет (docs/SOCIAL_PACKAGE.md, API_CONTRACTS «Соціальний пакет і геопошук»). Усі маршрути вимагають входу.
const uid = (id) => encodeURIComponent(id);

export const friendships = {
  list: (params) => api(`/friendships${params?.toString() ? `?${params}` : ''}`),
  request: (userId) => api('/friendships', json('POST', { user_id: userId })),
  /** action: accept | reject | withdraw */
  change: (userId, action) => api(`/friendships/${uid(userId)}`, json('PATCH', { action })),
  remove: (userId) => api(`/friendships/${uid(userId)}`, { method: 'DELETE' }),
};

export const blocks = {
  list: (params) => api(`/me/blocks${params?.toString() ? `?${params}` : ''}`),
  add: (userId) => api(`/me/blocks/${uid(userId)}`, { method: 'PUT' }),
  remove: (userId) => api(`/me/blocks/${uid(userId)}`, { method: 'DELETE' }),
};

export const favorites = {
  list: (params) => api(`/me/favorites${params?.toString() ? `?${params}` : ''}`),
  add: (activityId) => api(`/me/favorites/${uid(activityId)}`, { method: 'PUT' }),
  remove: (activityId) => api(`/me/favorites/${uid(activityId)}`, { method: 'DELETE' }),
};

export const invitations = {
  /** Лише організатор: Page<{user_id, created_at}> чинних запрошень. */
  list: (activityId, params) => api(`/activities/${uid(activityId)}/invitations${params?.toString() ? `?${params}` : ''}`),
  add: (activityId, userId) => api(`/activities/${uid(activityId)}/invitations/${uid(userId)}`, { method: 'PUT' }),
  remove: (activityId, userId) => api(`/activities/${uid(activityId)}/invitations/${uid(userId)}`, { method: 'DELETE' }),
};

export const activities = {
  /** @param {URLSearchParams} params */
  list: (params, key = 'activities') => api(`/activities${params?.toString() ? `?${params}` : ''}`, { key }),
  get: (id) => api(`/activities/${encodeURIComponent(id)}`, { key: `activity-${id}` }),
  create: (data) => api('/activities', json('POST', data)),
  update: (id, data) => api(`/activities/${encodeURIComponent(id)}`, json('PUT', data)),
  remove: (id) => api(`/activities/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  /** Організатор завершує план після початку; відкриває відгуки учасникам. */
  complete: (id) => api(`/activities/${encodeURIComponent(id)}/complete`, { method: 'POST' }),
  requestJoin: (id, message) => api(`/activities/${encodeURIComponent(id)}/requests`, json('POST', { message })),
  /** Вихід учасника з плану (сам учасник) або виключення (організатор). */
  removeParticipant: (id, userId) => api(`/activities/${encodeURIComponent(id)}/participants/${encodeURIComponent(userId)}`, { method: 'DELETE' }),
};

export const requests = {
  decide: (id, status) => api(`/requests/${encodeURIComponent(id)}`, json('PATCH', { status })),
};

const withQuery = (path, params) => (params?.toString() ? `${path}?${params}` : path);

/** FR-026: персональна стрічка доступних майбутніх планів. */
export const feed = (params) => api(withQuery('/recommendations/activities', params));

export const my = {
  /** Без параметрів — повний масив (головна); з pageParams() — Page<Activity>. */
  activities: (params) => api(withQuery('/my/activities', params)),
  requests: (params) => api(withQuery('/my/requests', params)),
};

export const chats = {
  /** include_restricted=true — разом із чатами, картка яких прихована після блокування (activity: null). */
  list: (params) => api(`/chats${params?.toString() ? `?${params}` : ''}`),
  direct: (params) => api(`/chats/direct${params?.toString() ? `?${params}` : ''}`),
  openDirect: (userId) => api('/chats/direct', json('POST', { user_id: userId })),
  directMessages: (id) => api(`/chats/direct/${encodeURIComponent(id)}/messages`, { key: `direct-${id}` }),
  directSend: (id, body) => api(`/chats/direct/${encodeURIComponent(id)}/messages`, json('POST', { body })),
  /** Стан прочитання: kind = group | direct, through_id — ID останнього показаного повідомлення. */
  markRead: (kind, id, throughId) => api(`/chats/${kind}/${encodeURIComponent(id)}/read`, json('PUT', { through_id: throughId })),
  messages: (id) => api(`/chats/${encodeURIComponent(id)}/messages`, { key: `chat-${id}` }),
  send: (id, body) => api(`/chats/${encodeURIComponent(id)}/messages`, json('POST', { body })),
};

export const admin = {
  overview: () => api('/admin/overview'),
  users: () => api('/admin/users'),
  activities: () => api('/admin/activities'),
  /** Скасування адміністратором з обовʼязковою причиною (1–500 символів), яка йде в журнал модерації. */
  removeActivity: (id, reason) => api(`/admin/activities/${encodeURIComponent(id)}`, json('DELETE', { reason })),
  actions: (params) => api(withQuery('/admin/actions', params)),
  // Модерація (docs/ENGAGEMENT.md): черга скарг, відгуки, видимість планів, журнал рішень, статистика.
  reports: (params) => api(withQuery('/admin/reports', params)),
  decideReport: (id, status, reason) => api(`/admin/reports/${encodeURIComponent(id)}`, json('PATCH', { status, reason })),
  reviews: (params) => api(withQuery('/admin/reviews', params)),
  setReviewHidden: (id, hidden, reason) => api(`/admin/reviews/${encodeURIComponent(id)}`, json('PATCH', { hidden, reason })),
  setActivityHidden: (id, hidden, reason) => api(`/admin/activities/${encodeURIComponent(id)}/visibility`, json('PATCH', { hidden, reason })),
  decisions: (params) => api(withQuery('/admin/moderation-decisions', params)),
  statistics: () => api('/admin/statistics'),
  /** FR-044: блокування (suspended) або відновлення (active) акаунта з причиною; сесії відкликаються. */
  setUserStatus: (id, status, reason) => api(`/admin/users/${encodeURIComponent(id)}/status`, json('PATCH', { status, reason })),
  accountActions: (params) => api(withQuery('/admin/account-actions', params)),
  /** FR-045: довідники категорій та інтересів разом з архівними. */
  catalog: () => api('/admin/catalog'),
  createCatalogItem: (kind, name) => api(`/admin/catalog/${kind}`, json('POST', { name })),
  updateCatalogItem: (kind, id, data) => api(`/admin/catalog/${kind}/${encodeURIComponent(id)}`, json('PATCH', data)),
};

/** Сповіщення: Page<{event_id,kind,actor_id,activity_id,conversation_id,review_id,created_at,read_at,...}>. */
export const notifications = {
  list: (params) => api(withQuery('/notifications', params), { key: 'notifications' }),
  markRead: (eventId) => api(`/notifications/${encodeURIComponent(eventId)}`, json('PATCH', { read: true })),
  /** {notifications, messages, group_messages, direct_messages} */
  unread: () => api('/me/unread'),
};

export const reviews = {
  /** Після спільної завершеної активності: {subject_id, rating 1–5, body?}. */
  create: (activityId, data) => api(`/activities/${encodeURIComponent(activityId)}/reviews`, json('POST', data)),
  forUser: (userId, params) => api(withQuery(`/users/${encodeURIComponent(userId)}/reviews`, params)),
};

export const reports = {
  /** {target_user_id | target_activity_id, reason 1–500}. */
  create: (data) => api('/reports', json('POST', data)),
  mine: (params) => api(withQuery('/me/reports', params)),
};

/** FR-014: фото профілю. Файл надсилається сирими байтами; сервер перевіряє вміст і перекодовує у WebP. */
export const photos = {
  mine: () => api('/me/photos'),
  ofUser: (userId) => api(`/users/${encodeURIComponent(userId)}/photos`),
  uploadAvatar: (file) => api('/me/photos/avatar', { method: 'POST', body: file }),
  upload: (file) => api('/me/photos', { method: 'POST', body: file }),
  remove: (id) => api(`/me/photos/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  reorder: (ids) => api('/me/photos/order', json('PUT', { ids })),
};

/** FR-022: історія пошуку власника (вимкнена за замовчуванням). kind = people | activities. */
export const history = {
  list: (kind) => api(withQuery('/me/search-history', new URLSearchParams(kind ? { kind } : {}))),
  record: (kind, params) => api('/me/search-history', json('POST', { kind, params })),
  remove: (id) => api(`/me/search-history/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  clear: (kind) => api(withQuery('/me/search-history', new URLSearchParams(kind ? { kind } : {})), { method: 'DELETE' }),
  settings: (enabled) => api('/me/search-history/settings', json('PUT', { enabled })),
};
