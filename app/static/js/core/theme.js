// Тема інтерфейсу: як у системі / світла / темна.
// Вибір — у localStorage (це налаштування вигляду, не персональні дані). Ранній застосунок теми — /static/theme-init.js.

const KEY = 'linkup_theme';
const ORDER = ['system', 'light', 'dark'];
const LABELS = { system: 'Тема: як у системі', light: 'Тема: світла', dark: 'Тема: темна' };
const ICONS = { system: 'monitor', light: 'sun', dark: 'moon' };

export function getTheme() {
  try { const v = localStorage.getItem(KEY); return ORDER.includes(v) ? v : 'system'; } catch { return 'system'; }
}

export function applyTheme(theme) {
  const root = document.documentElement;
  if (theme === 'system') root.removeAttribute('data-theme');
  else root.setAttribute('data-theme', theme);
  const dark = theme === 'dark' || (theme === 'system' && matchMedia('(prefers-color-scheme: dark)').matches);
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', dark ? '#0d0d0d' : '#f2f0ea');
}

export function setTheme(theme) {
  try { localStorage.setItem(KEY, theme); } catch { /* приватний режим */ }
  const change = () => applyTheme(theme);
  // Плавна зміна без «спалаху»; без анімації при зменшеному русі.
  if (document.startViewTransition && !matchMedia('(prefers-reduced-motion: reduce)').matches) document.startViewTransition(change);
  else change();
}

export function nextTheme(theme = getTheme()) { return ORDER[(ORDER.indexOf(theme) + 1) % ORDER.length]; }
export const themeLabel = (theme) => LABELS[theme];
export const themeIcon = (theme) => ICONS[theme];
