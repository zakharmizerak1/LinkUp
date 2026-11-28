// Адмін-панель. Перевірка ролі тут — лише для відображення; сервер відповідає 403 на кожен запит без ролі admin.
import { h, icon, mount } from '../core/dom.js';
import { getState, isAdmin } from '../core/store.js';
import { admin } from '../api/endpoints.js';
import { confirmDialog } from '../components/dialog.js';
import { toast, toastError } from '../components/toast.js';
import { loading, doneLoading, errorState, emptyState } from '../components/states.js';
import { formatShortDate } from '../core/format.js';
import { activityHref } from '../components/activity-card.js';
import { signInGate } from './gate.js';

export const adminPage = {
  title: 'Адмін-панель',
  render(container) {
    if (!getState().me) { signInGate(container, 'Адмін-панель', 'Увійди акаунтом адміністратора.'); return; }
    if (!isAdmin()) {
      container.append(h('section', { class: 'page container-narrow' }, emptyState({ iconName: 'lock', title: 'Доступ лише для адміністраторів', text: 'Якщо ти вважаєш, що це помилка, звернися до власника проєкту.', action: h('a', { class: 'btn btn-primary', href: '/' }, 'На головну'), headingLevel: 'h1' })));
      return;
    }
    const body = h('div', { class: 'stack', style: null });
    const refresh = h('button', { type: 'button', class: 'btn btn-secondary' }, 'Оновити');
    container.append(h('section', { class: 'page container', 'aria-labelledby': 'admin-title' },
      h('div', { class: 'page-head' }, h('div', {}, h('h1', { id: 'admin-title' }, 'Адмін-панель')), refresh),
      body));

    const load = async () => {
      loading(body, 'Завантажуємо дані', 3);
      try {
        const [stats, users, acts] = await Promise.all([admin.overview(), admin.users(), admin.activities()]);
        doneLoading(body);
        const stat = (value, label) => h('div', { class: 'stat' }, h('dt', {}, label), h('dd', { class: 'stat-value tabular' }, String(value ?? 0)));
        const removeButton = (a) => {
          const button = h('button', { type: 'button', class: 'btn btn-ghost btn-sm' }, icon('trash-2', 'icon icon-sm'), 'Прибрати', h('span', { class: 'visually-hidden' }, `: ${a.title}`));
          button.addEventListener('click', async () => {
            const ok = await confirmDialog({ title: 'Прибрати план з сайту?', message: `«${a.title}» більше не буде доступний у каталозі.`, confirmLabel: 'Прибрати', danger: true });
            if (!ok) return;
            try { await admin.removeActivity(a.id); toast('План прибрано'); load(); } catch (error) { toastError(error.message); }
          });
          return button;
        };
        mount(body,
          h('dl', { class: 'stats' },
            stat(stats.users, 'Користувачів'), stat(stats.activities, 'Планів'),
            stats.completed_activities != null ? stat(stats.completed_activities, 'Завершених') : null,
            stat(stats.pending_requests, 'Заявок чекають')),
          h('section', { class: 'stack', 'aria-labelledby': 'admin-users' },
            h('h2', { id: 'admin-users', class: 'h3' }, 'Користувачі'),
            h('div', { class: 'table-wrap' }, h('table', {},
              h('thead', {}, h('tr', {}, ['Ім’я', 'Email', 'Місто', 'Роль', 'Створено'].map((t) => h('th', { scope: 'col' }, t)))),
              h('tbody', {}, users.length ? users.map((u) => h('tr', {},
                h('td', {}, u.name), h('td', {}, u.email), h('td', {}, u.city || '—'),
                h('td', {}, h('span', { class: `badge${u.role === 'admin' ? ' badge-highlight' : ''}` }, u.role === 'admin' ? 'адмін' : 'користувач')),
                h('td', {}, formatShortDate(u.created_at)))) : h('tr', {}, h('td', { colspan: '5' }, 'Користувачів ще немає')))))),
          h('section', { class: 'stack', 'aria-labelledby': 'admin-acts' },
            h('h2', { id: 'admin-acts', class: 'h3' }, 'Плани'),
            h('div', { class: 'table-wrap' }, h('table', {},
              h('thead', {}, h('tr', {}, ['Назва', 'Організатор', 'Місто', 'Дата', h('span', { class: 'visually-hidden' }, 'Дії')].map((t) => h('th', { scope: 'col' }, t)))),
              h('tbody', {}, acts.length ? acts.map((a) => h('tr', {},
                h('td', {}, h('a', { href: activityHref(a.id) }, a.title)), h('td', {}, a.host?.name || ''), h('td', {}, a.city),
                h('td', {}, formatShortDate(a.starts_at)), h('td', {}, (a.status ?? 'open') === 'open' ? removeButton(a) : '—'))) : h('tr', {}, h('td', { colspan: '5' }, 'Планів ще немає')))))));
      } catch (error) {
        doneLoading(body);
        mount(body, errorState(error, load));
      }
    };
    refresh.addEventListener('click', load);
    load();
  },
};
