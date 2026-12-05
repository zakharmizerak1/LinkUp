// Мінімальний глобальний стан застосунку з підпискою на зміни.
// Стан сторінок (фільтри, вибрана активність) живе в URL, а не тут.

const state = {
  me: null,                                 // поточний користувач або null
  categories: [],                           // довідники з /api/categories, /api/interests, /api/districts
  interests: [],
  districts: [],
  unread: { notifications: 0, messages: 0 },
};

const listeners = new Set();

export const getState = () => state;

export function setState(patch) {
  Object.assign(state, patch);
  for (const listener of listeners) listener(state);
}

export function subscribe(listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export const interestName = (id) => state.interests.find((i) => i.id === id)?.name || '';
