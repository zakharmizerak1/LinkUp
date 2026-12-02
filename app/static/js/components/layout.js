// Шапка, мобільна нижня навігація та підвал. Перемальовуються при зміні сесії й маршруту.
import { h, icon, mount } from '../core/dom.js';
import { getState, isAdmin } from '../core/store.js';
import { initials } from '../core/format.js';
import { getTheme, nextTheme, setTheme, themeIcon, themeLabel } from '../core/theme.js';
import { openActivityForm } from './activity-form.js';
import { activityHref } from './activity-card.js';
import { navigate } from '../core/router.js';

/** Лічильник непрочитаного (GET /api/me/unread) поруч із пунктом меню; 99+ для великих чисел. */
const countBadge = (n, what) => (n > 0 ? h('span', { class: 'count-badge' }, n > 99 ? '99+' : String(n), h('span', { class: 'visually-hidden' }, ` ${what}`)) : null);
const unread = () => getState().unread || { notifications: 0, messages: 0 };

/** Після створення плану з шапки чи нижньої панелі — одразу відкриваємо його сторінку. */
const afterCreate = (activity) => {
  window.dispatchEvent(new CustomEvent('linkup:activity-saved', { detail: activity }));
  if (activity?.id) navigate(activityHref(activity.id));
};

/** Знак LinkUp: два кола, що перетинаються, — «зустріч». SVG через createElementNS, без innerHTML. */
export function brandLogo(href = '/') {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('class', 'brand-mark');
  svg.setAttribute('viewBox', '0 0 32 32');
  svg.setAttribute('aria-hidden', 'true');
  const circle = (cx, cls) => { const c = document.createElementNS(ns, 'circle'); c.setAttribute('cx', cx); c.setAttribute('cy', '16'); c.setAttribute('r', '9'); c.setAttribute('class', cls); return c; };
  svg.append(circle('12', 'mark-a'), circle('20', 'mark-b'));
  return h('a', { class: 'brand', href, 'aria-label': 'LinkUp — головна' }, svg, h('span', { 'aria-hidden': 'true' }, 'linkup'));
}

function navItems() {
  const signedIn = Boolean(getState().me);
  return [
    { href: '/', label: 'Головна', icon: 'house' },
    { href: '/explore', label: 'Плани', icon: 'compass' },
    signedIn ? { href: '/my-activities', label: 'Мої плани', icon: 'clipboard-list' } : null,
    signedIn ? { href: '/people', label: 'Люди', icon: 'users' } : null,
    signedIn ? { href: '/chats', label: 'Чати', icon: 'message-circle', badge: () => countBadge(unread().messages, 'непрочитаних повідомлень') } : null,
    { href: '/how', label: 'Як це працює', icon: 'info', desktopOnly: true },
    isAdmin() ? { href: '/admin', label: 'Адмін', icon: 'shield-check', desktopOnly: true } : null,
  ].filter(Boolean);
}

const isCurrent = (href) => (href === '/' ? location.pathname === '/' : location.pathname === href);

function themeButton() {
  const theme = getTheme();
  const button = h('button', { type: 'button', class: 'btn btn-icon btn-ghost', 'aria-label': `${themeLabel(theme)}. Змінити`, 'data-tooltip': themeLabel(theme) }, icon(themeIcon(theme)));
  button.addEventListener('click', () => { setTheme(nextTheme()); renderHeader(); document.querySelector('.site-header [data-tooltip]')?.focus(); });
  return button;
}

function userMenu(me) {
  const list = h('div', { class: 'menu-list', id: 'user-menu', hidden: true },
    h('a', { href: '/profile' }, icon('user'), 'Мій профіль'),
    h('a', { href: '/people' }, icon('users'), 'Люди'),
    h('a', { href: '/friends' }, icon('user-check'), 'Друзі'),
    h('a', { href: '/welcome' }, icon('sparkles'), 'Анкета'),
    isAdmin() ? h('a', { href: '/admin' }, icon('shield-check'), 'Адмін-панель') : null,
    h('div', { class: 'menu-sep', role: 'presentation' }),
    h('button', { type: 'button', dataset: { action: 'logout' } }, icon('log-out'), 'Вийти'));
  const toggle = h('button', { type: 'button', class: 'user-button', 'aria-expanded': 'false', 'aria-controls': 'user-menu' },
    h('span', { class: 'avatar avatar-sm', 'aria-hidden': 'true' }, initials(me.name)),
    h('span', { class: 'name' }, me.name),
    h('span', { class: 'visually-hidden' }, 'Меню акаунта'),
    icon('chevron-down', 'icon icon-sm'));
  const setOpen = (open) => { list.hidden = !open; toggle.setAttribute('aria-expanded', String(open)); };
  toggle.addEventListener('click', () => setOpen(list.hidden));
  const wrapper = h('div', { class: 'menu' }, toggle, list);
  wrapper.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !list.hidden) { setOpen(false); toggle.focus(); } });
  document.addEventListener('click', (e) => { if (!wrapper.contains(e.target)) setOpen(false); });
  list.addEventListener('click', (e) => { if (e.target.closest('a,button')) setOpen(false); });
  return wrapper;
}

export function renderHeader() {
  const root = document.getElementById('site-header');
  const { me } = getState();
  const nav = h('nav', { class: 'main-nav', 'aria-label': 'Основна навігація' },
    h('ul', { role: 'list' }, navItems().map((item) => h('li', {}, h('a', { href: item.href, 'aria-current': isCurrent(item.href) ? 'page' : null }, item.label, item.badge?.())))));
  const n = unread().notifications;
  const bell = me ? h('a', { class: 'btn btn-icon btn-ghost bell', href: '/notifications', 'aria-label': n ? `Сповіщення: ${n} нових` : 'Сповіщення', 'aria-current': isCurrent('/notifications') ? 'page' : null }, icon('bell'), countBadge(n, 'нових сповіщень')) : null;
  const actions = h('div', { class: 'header-actions' },
    themeButton(), bell,
    me
      ? [h('button', { type: 'button', class: 'btn btn-primary desktop-only', on: { click: () => openActivityForm({ onSaved: afterCreate }) } }, icon('plus'), 'Створити план'), userMenu(me)]
      : [h('a', { class: 'btn btn-ghost', href: `/welcome?auth=login&next=${encodeURIComponent(location.pathname + location.search)}` }, 'Увійти'),
         h('a', { class: 'btn btn-primary desktop-only', href: '/welcome' }, 'Створити акаунт')]);
  mount(root, h('div', { class: 'container header-inner' }, brandLogo(), nav, actions));
}

export function renderBottomNav() {
  const root = document.getElementById('bottom-nav');
  const { me } = getState();
  const link = (href, label, name) => h('li', {}, h('a', { href, 'aria-current': isCurrent(href) ? 'page' : null }, icon(name), label));
  const items = me
    ? [link('/', 'Головна', 'house'), link('/explore', 'Плани', 'compass'),
       h('li', { class: 'create' }, h('button', { type: 'button', on: { click: () => openActivityForm({ onSaved: afterCreate }) } }, icon('plus'), 'Створити')),
       h('li', {}, h('a', { href: '/chats', 'aria-current': isCurrent('/chats') ? 'page' : null }, icon('message-circle'), 'Чати', countBadge(unread().messages, 'непрочитаних'))), link('/my-activities', 'Мої', 'clipboard-list')]
    : [link('/', 'Головна', 'house'), link('/explore', 'Плани', 'compass'), link('/how', 'Як це працює', 'info'),
       h('li', {}, h('a', { href: `/welcome?auth=login&next=${encodeURIComponent(location.pathname + location.search)}` }, icon('log-in'), 'Увійти'))];
  mount(root, h('ul', { role: 'list' }, items));
}

export function renderFooter() {
  const root = document.getElementById('site-footer');
  mount(root, h('div', { class: 'container' },
    h('div', { class: 'footer-row' },
      h('span', {}, 'LinkUp: компанія для спільних планів у Львові. Навчальний проєкт з дисципліни «Бази даних».'),
      h('span', {}, h('a', { href: '/how' }, 'Як це працює'), ' · ', h('a', { href: '/static/design-system.html', dataset: { native: '' } }, 'Дизайн-система'))),
    h('p', { class: 'credits' },
      'Фото: Adam Jones (CC BY-SA 2.0), Maksym Kozlenko, Galvm, Aeou (CC BY-SA 4.0), Wikimedia Commons; зменшено й перекодовано. ',
      h('a', { href: '/static/img/photos/CREDITS.txt', dataset: { native: '' } }, 'Джерела й ліцензії'),
      '. Шрифти Onest і Literata: SIL OFL 1.1. Іконки Lucide: ISC.')));
}
