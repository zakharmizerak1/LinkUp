// Сесія користувача на клієнті.
//
// Зараз backend видає bearer-токен, тож тимчасово тримаємо його в sessionStorage (живе до закриття вкладки,
// не потрапляє в localStorage). Після переходу на серверні сесії з HttpOnly cookie (docs/security/CODEX_HANDOFF.md,
// H-05) цей модуль перестане зберігати токен: JavaScript його взагалі не бачитиме, а `authHeader()` поверне {}.

const TOKEN_KEY = 'linkup_token';
// Персональні уподобання, які мають зникати при виході (SEC-022).
const PERSONAL_KEYS = ['linkup_preferences', 'linkup_onboarding', 'linkup_category_prefs', 'linkup_funnel_v2'];

function storage(kind) {
  try { return kind === 'local' ? window.localStorage : window.sessionStorage; } catch { return null; }
}

export function getToken() {
  return storage('session')?.getItem(TOKEN_KEY) || null;
}

export function setToken(token) {
  storage('session')?.setItem(TOKEN_KEY, token);
  storage('local')?.removeItem(TOKEN_KEY); // прибираємо можливий старий запис зі старої версії
}

export function authHeader() {
  const token = getToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

/** Повне очищення клієнтського стану після виходу або відкликання сесії. */
export function clearSession() {
  storage('session')?.removeItem(TOKEN_KEY);
  storage('local')?.removeItem(TOKEN_KEY);
  for (const key of PERSONAL_KEYS) {
    storage('local')?.removeItem(key);
    storage('session')?.removeItem(key);
  }
}

/** Небезпечні для персональних даних ключі зі старої версії інтерфейсу переносимо в sessionStorage. */
export function migrateLegacyStorage() {
  const local = storage('local');
  if (!local) return;
  const legacy = local.getItem('linkup_preferences');
  if (legacy && !storage('session')?.getItem('linkup_onboarding')) storage('session')?.setItem('linkup_onboarding', legacy);
  local.removeItem('linkup_preferences');
  local.removeItem('linkup_funnel_v2');
}

/** Чернетка анкети гостя — лише в sessionStorage до створення акаунта. */
export function getOnboardingDraft() {
  try { return JSON.parse(storage('session')?.getItem('linkup_onboarding') || '{}'); } catch { return {}; }
}
export function saveOnboardingDraft(draft) {
  storage('session')?.setItem('linkup_onboarding', JSON.stringify(draft));
}
export function clearOnboardingDraft() {
  storage('session')?.removeItem('linkup_onboarding');
}

/** Улюблені категорії для сортування каталогу (API для них ще немає) — до виходу з акаунта. */
export function getCategoryPrefs() {
  try {
    const value = JSON.parse(storage('local')?.getItem('linkup_category_prefs') || '[]');
    return Array.isArray(value) ? value.filter(Number.isInteger) : [];
  } catch { return []; }
}
export function saveCategoryPrefs(ids) {
  storage('local')?.setItem('linkup_category_prefs', JSON.stringify(ids.filter(Number.isInteger)));
}
