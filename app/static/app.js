// Точка входу LinkUp (ES-модуль). Тут лише старт: сесія, довідники, маршрути.
// Логіка сторінок — у js/pages/*, спільні компоненти — у js/components/*, ядро — у js/core/*, API — у js/api/*.
// Архітектура: docs/design/FRONTEND_ARCHITECTURE.md

import { route, routePattern, fallback, render, startRouter, navigate } from './js/core/router.js';
import { setState, getState, subscribe } from './js/core/store.js';
import { clearSession, markSignedIn, migrateLegacyStorage } from './js/core/session.js';
import { applyTheme, getTheme } from './js/core/theme.js';
import { h, icon } from './js/core/dom.js';
import { auth, lookups, notifications } from './js/api/endpoints.js';
import { renderHeader, renderBottomNav, renderFooter } from './js/components/layout.js';
import { toast } from './js/components/toast.js';
import { homePage } from './js/pages/home.js';
import { explorePage } from './js/pages/explore.js';
import { renderActivity } from './js/pages/activity.js';
import { howPage } from './js/pages/how.js';
import { profilePage } from './js/pages/profile.js';
import { myActivitiesPage } from './js/pages/my-activities.js';
import { renderChatPage } from './js/pages/chats.js';
import { adminPage } from './js/pages/admin.js';
import { peoplePage } from './js/pages/people.js';
import { friendsPage } from './js/pages/friends.js';
import { notificationsPage } from './js/pages/notifications.js';
import { renderOnboarding } from './js/pages/onboarding.js';
import { renderAuth } from './js/pages/auth.js';
import { renderForgotPassword, renderResetPassword, renderVerifyEmail } from './js/pages/account.js';

route('/', homePage);
route('/explore', explorePage);
route('/how', howPage);
route('/profile', profilePage);
route('/my-activities', myActivitiesPage);
route('/chats', { title: 'Повідомлення', render: renderChatPage });
route('/admin', adminPage);
route('/people', peoplePage);
route('/friends', friendsPage);
route('/notifications', notificationsPage);
// Пряма адреса плану; ID обмежено як на сервері (додатне ціле).
routePattern(/^\/activities\/(?<id>[1-9]\d{0,9})$/, { title: 'План', render: (container, ctx) => renderActivity(container, Number(ctx.params.id)) });
route('/welcome', {
  title: (ctx) => ({ login: 'Вхід', signup: 'Реєстрація' }[ctx.query.get('auth')] || 'Анкета'),
  render(container, ctx) {
    document.body.dataset.layout = 'focus';
    if (ctx.query.has('auth')) {
      if (getState().me) { navigate('/', { replace: true }); return undefined; }
      renderAuth(container, ctx.query);
    } else {
      renderOnboarding(container);
    }
    return () => { delete document.body.dataset.layout; };
  },
});
// Листи підтвердження й відновлення (FR-004, FR-006): окрема «фокусна» розкладка без навігації застосунку.
const focusPage = (title, render) => ({
  title,
  render(container, ctx) {
    document.body.dataset.layout = 'focus';
    render(container, ctx);
    return () => { delete document.body.dataset.layout; };
  },
});
route('/forgot-password', focusPage('Відновлення пароля', renderForgotPassword));
route('/reset-password', focusPage('Новий пароль', renderResetPassword));
route('/verify-email', focusPage('Підтвердження email', renderVerifyEmail));
fallback({
  title: 'Сторінку не знайдено',
  render(container) {
    container.append(h('section', { class: 'page container error-page' },
      h('p', { class: 'error-code', 'aria-hidden': 'true' }, '404'),
      h('h1', {}, 'Такої сторінки немає'),
      h('p', { class: 'lead' }, 'Можливо, посилання застаріло або план уже видалили.'),
      h('div', { class: 'hero-actions' }, h('a', { class: 'btn btn-primary', href: '/' }, 'На головну'), h('a', { class: 'btn btn-secondary', href: '/explore' }, 'До планів'))));
  },
});

/** Лічильники непрочитаних сповіщень і повідомлень (GET /api/me/unread): після переходу й раз на хвилину. */
let unreadBusy = false;
export async function refreshUnread() {
  if (!getState().me || document.hidden || unreadBusy) return;
  unreadBusy = true;
  try {
    const u = await notifications.unread();
    const prev = getState().unread;
    if (!prev || prev.notifications !== u.notifications || prev.messages !== u.messages) setState({ unread: { notifications: u.notifications, messages: u.messages } });
  } catch { /* лічильник не критичний */ } finally { unreadBusy = false; }
}
window.addEventListener('linkup:unread-changed', refreshUnread);

async function logout() {
  try { await auth.logout(); } catch { /* навіть якщо сервер недоступний, локальний стан очищаємо */ }
  clearSession();
  setState({ me: null });
  navigate('/');
  toast('Ти вийшов(-ла) з акаунта');
}

function chrome() { renderHeader(); renderBottomNav(); }

async function start() {
  applyTheme(getTheme());
  migrateLegacyStorage();
  chrome(); // шапка й навігація одразу, щоб не зсувати макет після завантаження даних
  renderFooter();
  startRouter();
  document.addEventListener('click', (e) => { if (e.target.closest('[data-action="logout"]')) logout(); });
  window.addEventListener('linkup:route', chrome);
  window.addEventListener('linkup:route', refreshUnread);
  setInterval(refreshUnread, 60000);
  document.addEventListener('visibilitychange', refreshUnread);
  window.addEventListener('linkup:session-expired', () => {
    setState({ me: null, unread: null });
    toast('Сесія завершилась. Увійди знову.', { type: 'error' });
    // Перемальовуємо поточну сторінку: захищені розділи покажуть запрошення увійти замість застарілих даних.
    render();
  });
  matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => applyTheme(getTheme()));
  subscribe(chrome);

  try {
    const [categories, interests, districts] = await Promise.all([lookups.categories(), lookups.interests(), lookups.districts()]);
    setState({ categories, interests, districts });
  } catch { /* сторінки покажуть власну помилку з повтором */ }
  try {
    // Один запит без 401 для гостя: чи жива cookie-сесія, плюс свіжий CSRF-токен.
    const session = await auth.session();
    markSignedIn(session.authenticated);
    setState({ me: session.user });
  } catch { markSignedIn(false); }
  setState({ ready: true });
  await render();
}

start();
