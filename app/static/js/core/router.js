// Простий маршрутизатор на History API.
// Сервер віддає index.html для /, /explore, /how, /profile, /my-activities, /chats, /welcome, /admin, /people, /friends
// і для прямих адрес планів /activities/{id}. Вхід — /welcome?auth=login.

import { announce } from './dom.js';

const routes = new Map();
const patterns = [];
let notFound = null;
let currentCleanup = null;
let renderToken = 0;

/** route('/explore', { title, render(container, ctx) → cleanup?, auth?: bool }) */
export function route(path, definition) { routes.set(path, definition); }
export function fallback(definition) { notFound = definition; }
/** Маршрут з параметрами: routePattern(/^\/activities\/(?<id>[1-9]\d{0,9})$/, def) → ctx.params.id */
export function routePattern(regex, definition) { patterns.push([regex, definition]); }

/** Знаходить визначення маршруту й параметри для шляху. Чиста функція для тестів. */
export function matchRoute(pathname) {
  if (routes.has(pathname)) return { definition: routes.get(pathname), params: {} };
  for (const [regex, definition] of patterns) {
    const match = regex.exec(pathname);
    if (match) return { definition, params: { ...match.groups } };
  }
  return { definition: notFound, params: {} };
}

export function currentQuery() { return new URLSearchParams(location.search); }

/** Перехід без перезавантаження. replace=true — без нового запису історії. */
export function navigate(to, { replace = false } = {}) {
  const url = new URL(to, location.href);
  if (url.origin !== location.origin) { location.assign(url.href); return; }
  const target = url.pathname + url.search + url.hash;
  if (target === location.pathname + location.search + location.hash && !replace) { render(); return; }
  const go = () => {
    history[replace ? 'replaceState' : 'pushState']({}, '', target);
    return render();
  };
  if (document.startViewTransition && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
    document.startViewTransition(go);
  } else {
    go();
  }
}

/** Оновлює лише рядок запиту (фільтри) без перерендеру сторінки. */
export function updateQuery(params) {
  const search = params.toString();
  history.replaceState({}, '', location.pathname + (search ? `?${search}` : ''));
}

export async function render() {
  const token = ++renderToken;
  const { definition, params } = matchRoute(location.pathname);
  const container = document.getElementById('main');
  if (typeof currentCleanup === 'function') currentCleanup();
  currentCleanup = null;
  container.replaceChildren();
  container.removeAttribute('aria-busy');
  window.dispatchEvent(new CustomEvent('linkup:route', { detail: { path: location.pathname } }));
  const ctx = { query: currentQuery(), params, isCurrent: () => token === renderToken };
  const result = await definition.render(container, ctx);
  if (token !== renderToken) return;
  currentCleanup = typeof result === 'function' ? result : null;
  const title = typeof definition.title === 'function' ? definition.title(ctx) : definition.title;
  if (title) document.title = `${title} — LinkUp`;
  // Після переходу (не при першому завантаженні) фокус — на заголовок нової сторінки.
  if (!firstRender) {
    const heading = container.querySelector('h1');
    if (heading) {
      heading.setAttribute('tabindex', '-1');
      heading.focus({ preventScroll: true });
    }
    window.scrollTo({ top: 0 });
    announce(title || 'Сторінку завантажено');
  }
  firstRender = false;
}
let firstRender = true;

/** Перехоплює кліки по внутрішніх посиланнях з data-link. */
export function startRouter() {
  document.addEventListener('click', (event) => {
    const link = event.target.closest('a[href]');
    if (!link || event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    if (link.target === '_blank' || link.hasAttribute('download') || link.dataset.native !== undefined) return;
    const url = new URL(link.href, location.href);
    if (url.origin !== location.origin || url.pathname.startsWith('/static/') || url.pathname.startsWith('/api/') || url.pathname.startsWith('/docs')) return;
    event.preventDefault();
    navigate(url.pathname + url.search + url.hash);
  });
  window.addEventListener('popstate', () => render());
}
