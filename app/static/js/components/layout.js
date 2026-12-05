// Шапка, мобільна нижня навігація та підвал. Перемальовуються при зміні сесії й маршруту.
import { h, icon, mount } from '../core/dom.js';
import { getState } from '../core/store.js';
import { getTheme, nextTheme, setTheme, themeIcon, themeLabel } from '../core/theme.js';
import { navigate } from '../core/router.js';
import { openActivityForm } from './activity-form.js';
import { activityHref } from './activity-card.js';
import { avatar } from './avatar.js';

/** Лічильник непрочитаного поруч із пунктом меню; 99+ для великих чисел. */
const countBadge = (n, what) => (n > 0
  ? h('span', { class: 'count-badge' }, n > 99 ? '99+' : String(n), h('span', { class: 'visually-hidden' }, ` ${what}`))
  : null);
const unread = () => getState().unread;
const isCurrent = (href) => (href === '/' ? location.pathname === '/' : location.pathname.startsWith(href));
const createPlan = () => openActivityForm({ onSaved: (saved) => navigate(activityHref(saved.id)) });

/** Словесний знак LinkUp: «LINK» чорнилом і «UP» на жовтій плашці, як табличка маршруту. */
export function brandLogo(href = '/') {
  return h('a', { class: 'brand', href, 'aria-label': 'LinkUp — головна' },
    h('span', { 'aria-hidden': 'true' }, 'LINK'), h('span', { class: 'brand-up', 'aria-hidden': 'true' }, 'UP'));
}

function navItems(me) {
  const items = [{ href: '/', label: 'Головна' }, { href: '/explore', label: 'Плани' }];
  if (me) {
    items.push(
      { href: '/my-activities', label: 'Мої плани' },
      { href: '/people', label: 'Люди' },
      { href: '/messages', label: 'Повідомлення', badge: countBadge(unread().messages, 'непрочитаних повідомлень') },
    );
  }
  if (me?.role === 'admin') items.push({ href: '/admin', label: 'Адмін' });
  return items;
}

function themeButton() {
  const theme = getTheme();
  const button = h('button', { type: 'button', class: 'btn btn-icon btn-ghost', 'aria-label': `${themeLabel(theme)}. Змінити` }, icon(themeIcon(theme)));
  button.addEventListener('click', () => { setTheme(nextTheme()); renderHeader(); });
  return button;
}

function userMenu(me) {
  const list = h('div', { class: 'menu-list', id: 'user-menu', hidden: true },
    h('a', { href: '/profile' }, icon('user'), 'Мій профіль'),
    h('a', { href: '/friends' }, icon('user-check'), 'Друзі'),
    h('a', { href: '/notifications' }, icon('bell'), 'Сповіщення'),
    me.role === 'admin' ? h('a', { href: '/admin' }, icon('shield-check'), 'Адмінпанель') : null,
    h('div', { class: 'menu-sep', role: 'presentation' }),
    h('button', { type: 'button', dataset: { action: 'logout' } }, icon('log-out'), 'Вийти'));
  const toggle = h('button', { type: 'button', class: 'user-button', 'aria-expanded': 'false', 'aria-controls': 'user-menu' },
    avatar(me, 'sm'), h('span', { class: 'name' }, me.name),
    h('span', { class: 'visually-hidden' }, 'Меню акаунта'), icon('chevron-down', 'icon icon-sm'));
  const setOpen = (open) => { list.hidden = !open; toggle.setAttribute('aria-expanded', String(open)); };
  toggle.addEventListener('click', () => setOpen(list.hidden));
  const wrapper = h('div', { class: 'menu' }, toggle, list);
  wrapper.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !list.hidden) { setOpen(false); toggle.focus(); } });
  document.addEventListener('click', (e) => { if (!wrapper.contains(e.target)) setOpen(false); });
  list.addEventListener('click', (e) => { if (e.target.closest('a,button')) setOpen(false); });
  return wrapper;
}

export function renderHeader() {
  const { me } = getState();
  const nav = h('nav', { class: 'main-nav', 'aria-label': 'Основна навігація' },
    h('ul', { role: 'list' }, navItems(me).map((item) => h('li', {},
      h('a', { href: item.href, 'aria-current': isCurrent(item.href) ? 'page' : null }, item.label, item.badge)))));
  let actions;
  if (me) {
    const n = unread().notifications;
    const bell = h('a', { class: 'btn btn-icon btn-ghost bell', href: '/notifications', 'aria-label': n ? `Сповіщення: ${n} нових` : 'Сповіщення' },
      icon('bell'), countBadge(n, 'нових сповіщень'));
    actions = [themeButton(), bell,
      h('button', { type: 'button', class: 'btn btn-primary desktop-only', on: { click: createPlan } }, icon('plus'), 'Створити план'),
      userMenu(me)];
  } else {
    actions = [themeButton(),
      h('a', { class: 'btn btn-ghost', href: '/login' }, 'Увійти'),
      h('a', { class: 'btn btn-primary desktop-only', href: '/register' }, 'Створити акаунт')];
  }
  mount(document.getElementById('site-header'),
    h('div', { class: 'container header-inner' }, brandLogo(), nav, h('div', { class: 'header-actions' }, actions)));
}

export function renderBottomNav() {
  const { me } = getState();
  const link = (href, label, name, badge = null) => h('li', {},
    h('a', { href, 'aria-current': isCurrent(href) ? 'page' : null }, icon(name), label, badge));
  const items = me
    ? [link('/', 'Головна', 'house'), link('/explore', 'Плани', 'compass'),
       h('li', { class: 'create' }, h('button', { type: 'button', on: { click: createPlan } }, icon('plus'), 'Створити')),
       link('/messages', 'Листи', 'message-circle', countBadge(unread().messages, 'непрочитаних')),
       link('/my-activities', 'Мої', 'clipboard-list')]
    : [link('/', 'Головна', 'house'), link('/explore', 'Плани', 'compass'),
       link('/register', 'Реєстрація', 'user-plus'), link('/login', 'Увійти', 'log-in')];
  mount(document.getElementById('bottom-nav'), h('ul', { role: 'list' }, items));
}

export function renderFooter() {
  mount(document.getElementById('site-footer'), h('div', { class: 'container' },
    h('div', { class: 'footer-row' },
      h('span', {}, h('b', { class: 'footer-mark' }, 'LINKUP'),
        ' · компанія для спільних планів у Львові. Навчальний проєкт з дисципліни «Бази даних».')),
    h('p', { class: 'credits' },
      'Фото: Adam Jones (CC BY-SA 2.0), Maksym Kozlenko, Galvm, Aeou (CC BY-SA 4.0), Wikimedia Commons; зменшено й перекодовано. ',
      h('a', { href: '/static/img/photos/CREDITS.txt', dataset: { native: '' } }, 'Джерела й ліцензії'),
      '. Шрифти Unbounded і Commissioner: SIL OFL 1.1. Іконки Lucide: ISC. Карта: © OpenStreetMap.')));
}
