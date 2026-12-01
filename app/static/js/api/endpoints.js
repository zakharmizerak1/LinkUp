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
};

export const me = {
  get: () => api('/me'),
  update: (data) => api('/me', json('PUT', data)),
  changePassword: (data) => api('/me/password', json('POST', data)),
  /** Заплановано: повний профіль (`ProfileUpdate`, app/profiles.py). До підключення — ApiError kind 'unavailable'. */
  saveProfile: (data) => api('/me/onboarding', json('PUT', data)),
};

export const lookups = {
  categories: () => api('/categories'),
  interests: () => api('/interests'),
  districts: () => api('/districts'),
  /** Заплановано (NEXT_DATABASE_PACKAGE, пакет 1): довідник цілей. */
  goals: () => api('/goals'),
};

export const users = {
  get: (id) => api(`/users/${encodeURIComponent(id)}`, { key: `user-${id}` }),
  /** Заплановано: GET /api/users з фільтрами й Page<{id,name,bio,age,district_id}>. */
  search: (params) => api(`/users?${params}`, { key: 'people-search' }),
  /** Заплановано: Page<{id,name,common_interests,match_percent}>. */
  recommended: (params) => api(`/recommendations/users${params?.toString() ? `?${params}` : ''}`),
};

// Соціальний пакет (docs/SOCIAL_PACKAGE.md, API_CONTRACTS «Соціальний пакет і геопошук» у feature/profiles-onboarding).
// Усі маршрути нижче заплановані; клієнт показує стан «ще підключається», доки сервер відповідає типовим 404.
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
  requestJoin: (id, message) => api(`/activities/${encodeURIComponent(id)}/requests`, json('POST', { message })),
  /** Вихід учасника з плану (сам учасник) або виключення (організатор). */
  removeParticipant: (id, userId) => api(`/activities/${encodeURIComponent(id)}/participants/${encodeURIComponent(userId)}`, { method: 'DELETE' }),
};

export const requests = {
  decide: (id, status) => api(`/requests/${encodeURIComponent(id)}`, json('PATCH', { status })),
};

const withQuery = (path, params) => (params?.toString() ? `${path}?${params}` : path);

export const my = {
  /** Без параметрів — повний масив (головна); з pageParams() — Page<Activity>. */
  activities: (params) => api(withQuery('/my/activities', params)),
  requests: (params) => api(withQuery('/my/requests', params)),
};

export const chats = {
  list: () => api('/chats'),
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
};
