// Точка входу LinkUp (ES-модуль): маршрути, сесія, довідники, лічильники непрочитаного.
// Сторінки — у js/pages/*, спільні компоненти — у js/components/*, ядро — у js/core/*, запити — у js/api.js.
import { route, routePattern, fallback, render, startRouter, navigate } from './js/core/router.js';
import { setState, getState, subscribe } from './js/core/store.js';
import { applyTheme, getTheme } from './js/core/theme.js';
import { h } from './js/core/dom.js';
import { api, setCsrfToken } from './js/api.js';
import { renderHeader, renderBottomNav, renderFooter } from './js/components/layout.js';
import { toast } from './js/components/toast.js';
import { homePage } from './js/pages/home.js';
import { explorePage } from './js/pages/explore.js';
import { renderActivity } from './js/pages/activity.js';
import { myActivitiesPage } from './js/pages/my-activities.js';
import { peoplePage } from './js/pages/people.js';
import { profilePage } from './js/pages/profile.js';
import { friendsPage } from './js/pages/friends.js';
import { messagesPage } from './js/pages/messages.js';
import { notificationsPage } from './js/pages/notifications.js';
import { adminPage } from './js/pages/admin.js';
import { renderAuth } from './js/pages/auth.js';

/** Вхід і реєстрація — у «фокусній» розкладці без навігації застосунку. */
const authPage = (title, mode) => ({
  title,
  render(container, ctx) {
    if (getState().me) { navigate('/', { replace: true }); return undefined; }
    document.body.dataset.layout = 'focus';
    renderAuth(container, ctx.query, mode);
    return () => { delete document.body.dataset.layout; };
  },
});

route('/', homePage);
route('/explore', explorePage);
route('/my-activities', myActivitiesPage);
route('/people', peoplePage);
route('/profile', profilePage);
route('/friends', friendsPage);
route('/messages', messagesPage);
route('/notifications', notificationsPage);
route('/admin', adminPage);
route('/login', authPage('Вхід', 'login'));
route('/register', authPage('Реєстрація', 'register'));
// Адреси з ID; ID обмежено як на сервері (додатне ціле).
routePattern(/^\/activities\/(?<id>[1-9]\d{0,9})$/, { title: 'План', render: (container, ctx) => renderActivity(container, Number(ctx.params.id)) });
routePattern(/^\/people\/(?<id>[1-9]\d{0,9})$/, peoplePage);
routePattern(/^\/messages\/(?<id>[1-9]\d{0,9})$/, messagesPage);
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

/** Лічильники непрочитаних сповіщень і повідомлень: після переходу, після подій і раз на хвилину. */
async function refreshUnread() {
  if (!getState().me || document.hidden) return;
  try {
    const unread = await api('/notifications/unread');
    const prev = getState().unread;
    if (prev.notifications !== unread.notifications || prev.messages !== unread.messages) setState({ unread });
  } catch { /* лічильник не критичний */ }
}

async function logout() {
  try { await api('/auth/logout', { method: 'POST' }); } catch { /* локальний стан очищаємо все одно */ }
  setCsrfToken(null);
  setState({ me: null, unread: { notifications: 0, messages: 0 } });
  navigate('/');
  toast('Ти вийшов(-ла) з акаунта');
}

function chrome() { renderHeader(); renderBottomNav(); }

async function start() {
  applyTheme(getTheme());
  chrome(); // шапка одразу, щоб макет не зсувався після завантаження даних
  renderFooter();
  startRouter();
  document.addEventListener('click', (e) => { if (e.target.closest('[data-action="logout"]')) logout(); });
  window.addEventListener('linkup:route', chrome);
  window.addEventListener('linkup:route', refreshUnread);
  window.addEventListener('linkup:unread-changed', refreshUnread);
  document.addEventListener('visibilitychange', refreshUnread);
  setInterval(refreshUnread, 60000);
  // Сервер відповів 401: сесія завершилась (вихід на іншому пристрої, блокування, зміна пароля).
  window.addEventListener('linkup:signed-out', () => {
    if (!getState().me) return;
    setCsrfToken(null);
    setState({ me: null, unread: { notifications: 0, messages: 0 } });
    toast('Сесія завершилась. Увійди знову.', { type: 'error' });
    render();
  });
  matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => applyTheme(getTheme()));
  subscribe(chrome);

  try {
    const [categories, interests, districts] = await Promise.all([api('/categories'), api('/interests'), api('/districts')]);
    setState({ categories, interests, districts });
  } catch { /* сторінки покажуть власну помилку з повтором */ }
  try {
    const session = await api('/auth/session');
    setCsrfToken(session.csrf_token);
    setState({ me: session.user });
  } catch { /* гість */ }
  await render();
}

start();
