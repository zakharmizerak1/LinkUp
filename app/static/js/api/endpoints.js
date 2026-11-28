// Обгортки лише для реально наявних маршрутів API (docs/API_CONTRACTS.md у гілці Codex, app/main.py).
// Нових кінцевих точок тут не вигадуємо: потреби оформлюються запитом у docs/security/CODEX_HANDOFF.md.

import { api } from './client.js';

const json = (method, body) => ({ method, body });

export const auth = {
  register: (data) => api('/auth/register', json('POST', data)),
  login: (data) => api('/auth/login', json('POST', data)),
  logout: () => api('/auth/logout', { method: 'POST' }),
};

export const me = {
  get: () => api('/me'),
  update: (data) => api('/me', json('PUT', data)),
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
};

export const requests = {
  decide: (id, status) => api(`/requests/${encodeURIComponent(id)}`, json('PATCH', { status })),
};

export const my = {
  activities: () => api('/my/activities'),
  requests: () => api('/my/requests'),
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
  removeActivity: (id) => api(`/admin/activities/${encodeURIComponent(id)}`, { method: 'DELETE' }),
};
