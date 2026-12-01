// Адмін-панель. Перевірка ролі тут — лише для відображення; сервер відповідає 403 на кожен запит без ролі admin.
import { h, icon, mount } from '../core/dom.js';
import { getState, isAdmin } from '../core/store.js';
import { admin } from '../api/endpoints.js';
import { openDialog } from '../components/dialog.js';
import { field, validate, showServerError, formError, submitButton, withBusy } from '../components/form.js';
import { loadMore } from '../components/load-more.js';
import { pageParams, readPage } from '../api/pagination.js';
import { toast } from '../components/toast.js';
import { loading, doneLoading, errorState, emptyState } from '../components/states.js';
import { formatShortDate } from '../core/format.js';
import { activityHref } from '../components/activity-card.js';
import { signInGate } from './gate.js';

/** Скасування плану адміністратором: причина обовʼязкова (1–500 символів) і потрапляє в журнал модерації. */
function cancelWithReason(activity, onDone) {
  const reason = field({ label: 'Причина', name: 'reason', type: 'textarea', required: true, maxlength: 500, rows: 3, hint: 'Її бачать адміністратори в журналі модерації. Не додавай персональних даних.' });
  const submit = submitButton('Скасувати план', { variant: 'danger' });
  const cancel = h('button', { type: 'button', class: 'btn btn-secondary' }, 'Назад');
  const form = h('form', { class: 'stack', novalidate: true }, reason.el, formError(), h('div', { class: 'dialog-actions' }, cancel, submit));
  const { close } = openDialog({ title: 'Скасувати план?', description: `«${activity.title}» зникне з каталогу, учасники побачать скасування.`, body: [form] });
  cancel.addEventListener('click', close);
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    const text = form.elements.reason.value.trim();
    form.elements.reason.value = text;
    if (!validate(form)) return;
    try {
      await withBusy(submit, () => admin.removeActivity(activity.id, text));
      close();
      toast('План скасовано, причину записано');
      onDone();
    } catch (error) { showServerError(form, error); }
  });
}

const ACTION_LABELS = { cancel_activity: 'Скасування плану' };

/** Журнал модерації з серверною пагінацією (GET /api/admin/actions). */
function actionsLog() {
  const body = h('tbody', {});
  const row = (a) => h('tr', {},
    h('td', {}, formatShortDate(a.created_at)), h('td', {}, ACTION_LABELS[a.action] || a.action),
    h('td', {}, h('a', { href: activityHref(a.target_activity_id) }, `План #${a.target_activity_id}`)),
    h('td', { class: 'cell-wrap' }, a.reason || '—'));
  const more = loadMore({ fetchPage: (offset) => admin.actions(pageParams(null, offset)), append: (items) => body.append(...items.map(row)) });
  const section = h('section', { class: 'stack', 'aria-labelledby': 'admin-log' },
    h('h2', { id: 'admin-log', class: 'h3' }, 'Журнал модерації'),
    h('div', { class: 'table-wrap' }, h('table', {},
      h('thead', {}, h('tr', {}, ['Коли', 'Дія', 'Ціль', 'Причина'].map((t) => h('th', { scope: 'col' }, t)))), body)),
    more.node);
  return {
    section,
    fill(data) {
      const page = readPage(data);
      body.replaceChildren(...(page.items.length ? page.items.map(row) : [h('tr', {}, h('td', { colspan: '4' }, 'Дій модерації ще не було'))]));
      more.setNext(page.next);
    },
  };
}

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
        const [stats, users, acts, actions] = await Promise.all([admin.overview(), admin.users(), admin.activities(), admin.actions(pageParams(null, 0))]);
        const log = actionsLog();
        log.fill(actions);
        doneLoading(body);
        const stat = (value, label) => h('div', { class: 'stat' }, h('dt', {}, label), h('dd', { class: 'stat-value tabular' }, String(value ?? 0)));
        const removeButton = (a) => {
          const button = h('button', { type: 'button', class: 'btn btn-ghost btn-sm' }, icon('trash-2', 'icon icon-sm'), 'Скасувати', h('span', { class: 'visually-hidden' }, `: ${a.title}`));
          button.addEventListener('click', () => cancelWithReason(a, load));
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
                h('td', {}, formatShortDate(a.starts_at)), h('td', {}, (a.status ?? 'open') === 'open' ? removeButton(a) : '—'))) : h('tr', {}, h('td', { colspan: '5' }, 'Планів ще немає')))))),
          log.section);
      } catch (error) {
        doneLoading(body);
        mount(body, errorState(error, load));
      }
    };
    refresh.addEventListener('click', load);
    load();
  },
};
