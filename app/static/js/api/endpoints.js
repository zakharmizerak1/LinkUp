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
};

export const lookups = {
  categories: () => api('/categories'),
  interests: () => api('/interests'),
};

export const users = {
  get: (id) => api(`/users/${encodeURIComponent(id)}`),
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
