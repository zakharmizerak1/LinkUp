// Мінімальний глобальний стан застосунку з підпискою на зміни.
// Стан сторінок (фільтри, вибрана активність) живе в URL, а не тут.

const state = {
  me: null,          // поточний користувач або null
  categories: [],    // довідник категорій
  interests: [],     // довідник інтересів
  ready: false,      // довідники й сесію завантажено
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

export const isSignedIn = () => Boolean(state.me);
export const isAdmin = () => state.me?.role === 'admin';
