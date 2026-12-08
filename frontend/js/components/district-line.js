// Район як лінія маршруту: літера й колір, як номер трамвая на зупинці (концепція C).
// Колір задає клас (CSP забороняє inline-стилі); список районів приходить із GET /api/districts під час старту.
import { h } from '../core/dom.js';
import { getState } from '../core/store.js';

const LINES = {
  'Галицький': 'gal', 'Личаківський': 'lych', 'Шевченківський': 'shev',
  'Франківський': 'fra', 'Сихівський': 'syk', 'Залізничний': 'zal',
};

/** { id, name, slug, letter } або null, якщо район не вказано чи довідник ще не завантажено. */
export function districtInfo(id) {
  if (!id) return null;
  const d = (getState().districts || []).find((x) => x.id === id);
  if (!d) return null;
  return { id: d.id, name: d.name, slug: LINES[d.name] || 'none', letter: d.name.slice(0, 1).toUpperCase() };
}

/** Квадратний знак лінії. Назву району завжди дублює текст поруч або aria-label — колір не єдиний носій змісту. */
export function districtLine(id, { size = '', labelled = false } = {}) {
  const d = districtInfo(id);
  if (!d) return null;
  return h('span', {
    class: `line line-${d.slug}${size ? ` line-${size}` : ''}`,
    'aria-hidden': labelled ? null : 'true',
    'aria-label': labelled ? `${d.name} район` : null,
    role: labelled ? 'img' : null,
    title: `${d.name} район`,
  }, d.letter);
}
