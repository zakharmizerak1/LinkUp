// Збереження профілю й довідники анкети.
// PUT /api/me/profile — повна заміна профілю (`ProfileUpdate`); PUT /api/me/onboarding — те саме з обовʼязковою
// датою народження й позначкою завершеної анкети. Відповідь — OwnerProfile; `me` у сторі оновлюється з GET /api/me.
import { me as meApi, lookups } from './endpoints.js';
import { toProfilePayload } from '../core/social-model.js';
import { getState, setState } from '../core/store.js';

/** Ключі помилок сервера `preferences.age_max` / `visibility.show_age` → імена полів форми (`age_max`). */
export function flattenFields(fields = {}) {
  return Object.fromEntries(Object.entries(fields).map(([k, v]) => [k.replace(/^(preferences|visibility)\./, ''), v]));
}

export async function persistProfile(model, { complete = false } = {}) {
  const payload = toProfilePayload(model);
  try {
    await (complete ? meApi.completeOnboarding(payload) : meApi.saveProfile(payload));
  } catch (error) {
    if (error?.fields) error.fields = flattenFields(error.fields);
    throw error;
  }
  try { setState({ me: await meApi.get() }); } catch { /* сторінка покаже актуальні дані після перезавантаження */ }
}

let cache = null;

/** Довідники: інтереси й категорії зі стору, райони й цілі — запитом (кешуються на час сесії сторінки). */
export async function loadLookups() {
  if (cache) return cache;
  const { interests, categories } = getState();
  const [districts, goals] = await Promise.all([lookups.districts(), lookups.goals()]);
  cache = { interests, categories, districts, goals };
  return cache;
}
