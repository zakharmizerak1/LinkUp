// Сесія користувача на клієнті.
//
// Токен сесії живе лише в HttpOnly cookie (H-05): JavaScript його не бачить і нікуди не зберігає.
// Тут лишається тільки прапорець «користувач увійшов» у пам'яті вкладки, щоб відрізнити
// завершення сесії (401 після входу) від звичайної відповіді для гостя.

const LEGACY_TOKEN_KEY = 'linkup_token';
// Персональні уподобання, які мають зникати при виході (SEC-022).
const PERSONAL_KEYS = ['linkup_preferences', 'linkup_onboarding', 'linkup_category_prefs', 'linkup_funnel_v2'];

let signedIn = false;

function storage(kind) {
  try { return kind === 'local' ? window.localStorage : window.sessionStorage; } catch { return null; }
}

export function isSignedIn() { return signedIn; }
export function markSignedIn(value) { signedIn = Boolean(value); }

/** Повне очищення клієнтського стану після виходу або відкликання сесії. */
export function clearSession() {
  signedIn = false;
  storage('session')?.removeItem(LEGACY_TOKEN_KEY);
  storage('local')?.removeItem(LEGACY_TOKEN_KEY);
  for (const key of PERSONAL_KEYS) {
    storage('local')?.removeItem(key);
    storage('session')?.removeItem(key);
  }
}

/** Небезпечні для персональних даних ключі зі старої версії інтерфейсу переносимо в sessionStorage. */
export function migrateLegacyStorage() {
  // Токени попередньої версії (bearer у сховищі) більше не дійсні й не повинні лишатися у браузері.
  storage('session')?.removeItem(LEGACY_TOKEN_KEY);
  const local = storage('local');
  if (!local) return;
  local.removeItem(LEGACY_TOKEN_KEY);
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
