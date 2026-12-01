// Збереження профілю й довідники анкети.
// Повний профіль іде в запланований PUT /api/me/onboarding (`ProfileUpdate`). Поки маршрут не підключено,
// зберігаємо підмножину, яку приймає чинний PUT /api/me, і чесно повідомляємо, що решта не збережена.
import { me as meApi, lookups } from './endpoints.js';
import { toProfilePayload, legacyPayload } from '../core/social-model.js';
import { getState, setState } from '../core/store.js';

/**
 * → { full: true } — збережено все; { full: false } — лише імʼя, місто, опис та інтереси.
 * Після збереження оновлює `me` у сторі свіжою відповіддю GET /api/me.
 */
export async function persistProfile(model) {
  let full = true;
  try {
    await meApi.saveProfile(toProfilePayload(model));
  } catch (error) {
    if (error?.kind !== 'unavailable') throw error;
    full = false;
    await meApi.update(legacyPayload(model));
  }
  try { setState({ me: await meApi.get() }); } catch { /* сторінка покаже актуальні дані після перезавантаження */ }
  return { full };
}

let cache = null;

/** Довідники: інтереси й категорії зі стору, райони й цілі — запитом. Відсутній маршрут цілей → goals: null. */
export async function loadLookups() {
  if (cache) return cache;
  const { interests, categories } = getState();
  const [districts, goals] = await Promise.all([
    lookups.districts().catch(() => []),
    lookups.goals().catch((error) => { if (error?.kind === 'unavailable') return null; throw error; }),
  ]);
  cache = { interests, categories, districts, goals };
  return cache;
}
