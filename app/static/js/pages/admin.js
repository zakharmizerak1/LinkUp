// Адмін-панель. Перевірка ролі тут — лише для відображення; сервер відповідає 403 на кожен запит без ролі admin.
import { h, icon, mount } from '../core/dom.js';
import { getState, isAdmin } from '../core/store.js';
import { admin } from '../api/endpoints.js';
import { openDialog } from '../components/dialog.js';
import { field, validate, showServerError, formError, submitButton, withBusy } from '../components/form.js';
import { loadMore } from '../components/load-more.js';
import { pageParams, readPage } from '../api/pagination.js';
import { REPORT_STATUS, REPORT_NEXT } from '../core/social-model.js';
import { toast, toastError } from '../components/toast.js';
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

/**
 * Горизонтальні стовпчики як таблиця (доступна альтернатива графіку): rows [{label, value}].
 * Дані — лише реальні агрегати GET /api/admin/statistics.
 */
function barChart(title, rows, unit = '') {
  const max = Math.max(1, ...rows.map((r) => r.value));
  return h('figure', { class: 'chart' },
    h('figcaption', { class: 'h4' }, title),
    rows.length ? h('table', { class: 'bar-table' },
      h('thead', { class: 'visually-hidden' }, h('tr', {}, h('th', { scope: 'col' }, 'Назва'), h('th', { scope: 'col' }, 'Значення'))),
      h('tbody', {}, rows.map((r) => {
        const bar = h('span', { class: 'bar' });
        bar.style.inlineSize = `${Math.round((r.value / max) * 100)}%`;
        return h('tr', {}, h('th', { scope: 'row' }, r.label), h('td', {}, h('div', { class: 'bar-cell' }, h('span', { class: 'bar-track', 'aria-hidden': 'true' }, bar), h('span', { class: 'tabular' }, `${r.value}${unit}`))));
      }))) : h('p', { class: 'muted small' }, 'Даних поки немає.'));
}

/** Діалог «рішення з причиною» для скарг, відгуків і видимості планів (усе пишеться в журнал модерації). */
function decide({ title, description, choices, onSubmit, done, fieldLabel = 'Причина', fieldHint = 'Потрапить у журнал модерації.' }) {
  const reason = field({ label: fieldLabel, name: 'reason', type: 'textarea', required: true, maxlength: 500, rows: 3, hint: fieldHint });
  const options = choices.length > 1 ? h('fieldset', { class: 'field' }, h('legend', { class: 'field-label' }, 'Рішення'),
    choices.map((c, i) => h('label', { class: 'check-row' }, h('input', { type: 'radio', name: 'choice', value: c.value, checked: i === 0 }), h('span', {}, c.label)))) : null;
  const submit = submitButton('Підтвердити');
  const cancel = h('button', { type: 'button', class: 'btn btn-secondary' }, 'Назад');
  const form = h('form', { class: 'stack', novalidate: true }, options, reason.el, formError(), h('div', { class: 'dialog-actions' }, cancel, submit));
  const { close } = openDialog({ title, description, body: [form] });
  cancel.addEventListener('click', close);
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    form.elements.reason.value = form.elements.reason.value.trim();
    if (!validate(form)) return;
    const choice = form.querySelector('input[name=choice]:checked')?.value ?? choices[0].value;
    try {
      await withBusy(submit, () => onSubmit(choice, form.elements.reason.value));
      close();
      toast('Рішення збережено');
      done();
    } catch (error) { showServerError(form, error); }
  });
}

const statusBadge = (status) => h('span', { class: `badge${status === 'open' ? ' badge-warning' : status === 'resolved' ? ' badge-success' : ''}` }, REPORT_STATUS[status] || status);

/** Старі адмінські списки повертають масив з limit/offset: просимо на один більше, щоб знати про наступну сторінку. */
const arrayPage = (call) => async (offset) => {
  const rows = await call(new URLSearchParams({ limit: '51', offset: String(offset) }));
  return { items: rows.slice(0, 50), next_offset: rows.length > 50 ? offset + 50 : null };
};

/** Таблиця зі сторінками (Page<T>) і «Показати ще». */
function pagedTable(container, { columns, fetchPage, row, empty }) {
  const load = async () => {
    loading(container, 'Завантажуємо', 2);
    try {
      const first = readPage(await fetchPage(0));
      doneLoading(container);
      const tbody = h('tbody', {}, first.items.map(row));
      const more = loadMore({ fetchPage, append: (items) => tbody.append(...items.map(row)) });
      more.setNext(first.next);
      mount(container, first.items.length
        ? h('div', { class: 'stack' }, h('div', { class: 'table-wrap' }, h('table', {}, h('thead', {}, h('tr', {}, columns.map((c) => h('th', { scope: 'col' }, c)))), tbody)), more.node)
        : h('p', { class: 'muted' }, empty));
    } catch (error) { doneLoading(container); mount(container, errorState(error, load, { headingLevel: 'h3' })); }
  };
  load();
  return load;
}

const TABS = [
  { id: 'overview', label: 'Огляд' },
  { id: 'reports', label: 'Скарги' },
  { id: 'reviews', label: 'Відгуки' },
  { id: 'plans', label: 'Плани' },
  { id: 'users', label: 'Користувачі' },
  { id: 'catalog', label: 'Довідники' },
  { id: 'log', label: 'Журнал' },
];

const DECISION_LABELS = {
  begin_report_review: 'Скаргу взято в роботу', resolve_report: 'Скаргу вирішено', dismiss_report: 'Скаргу відхилено',
  hide_review: 'Відгук приховано', restore_review: 'Відгук відновлено', hide_activity: 'План приховано', restore_activity: 'План відновлено',
};

const tabRenderers = {
  async overview(panel) {
    loading(panel, 'Завантажуємо статистику', 3);
    const [overview, stats] = await Promise.all([admin.overview(), admin.statistics()]);
    doneLoading(panel);
    const stat = (value, label) => h('div', { class: 'stat' }, h('dt', {}, label), h('dd', { class: 'stat-value tabular' }, String(value ?? 0)));
    const reportsByStatus = Object.entries(stats.reports || {}).map(([k, v]) => ({ label: REPORT_STATUS[k] || k, value: v }));
    mount(panel,
      h('dl', { class: 'stats' }, stat(stats.users, 'Користувачів'), stat(stats.activities, 'Планів'), stat(stats.completed_activities, 'Завершених'),
        stat(overview.pending_requests, 'Заявок чекають'), stat(Object.values(stats.reports || {}).reduce((a, b) => a + b, 0), 'Скарг усього')),
      h('div', { class: 'chart-grid' },
        barChart('Реєстрації за днями (UTC, до 30 днів)', [...(stats.registrations || [])].sort((a, b) => String(a.day).localeCompare(String(b.day))).map((r) => ({ label: formatShortDate(r.day), value: r.count }))),
        barChart('Плани за категоріями', (stats.categories || []).map((c) => ({ label: c.name, value: c.activities }))),
        barChart('Завершені плани за категоріями', (stats.categories || []).map((c) => ({ label: c.name, value: c.completed }))),
        barChart('Популярні інтереси (людей)', (stats.interests || []).map((i) => ({ label: i.name, value: i.users }))),
        barChart('Скарги за статусом', reportsByStatus)));
  },
  reports(panel) {
    const filter = h('select', { class: 'select', id: 'report-status' },
      [['', 'Усі'], ...Object.entries(REPORT_STATUS)].map(([v, l]) => h('option', { value: v, selected: v === 'open' }, l)));
    const box = h('div', {});
    mount(panel, h('div', { class: 'stack' }, h('div', { class: 'field' }, h('label', { class: 'field-label', for: 'report-status' }, 'Статус'), filter), box));
    const run = () => pagedTable(box, {
      columns: ['Коли', 'Ціль', 'Причина', 'Статус', 'Дії'],
      empty: 'Скарг із таким статусом немає.',
      fetchPage: (offset) => { const q = pageParams(null, offset); if (filter.value) q.set('status', filter.value); return admin.reports(q); },
      row: (r) => h('tr', {},
        h('td', {}, formatShortDate(r.created_at)),
        h('td', {}, r.target_activity_id ? h('a', { href: activityHref(r.target_activity_id) }, `План #${r.target_activity_id}`) : h('a', { href: `/people?user=${r.target_user_id}` }, `Користувач #${r.target_user_id}`)),
        h('td', { class: 'cell-wrap' }, r.reason), h('td', {}, statusBadge(r.status)),
        h('td', {}, REPORT_NEXT[r.status]?.length ? h('button', { type: 'button', class: 'btn btn-secondary btn-sm', on: { click: () => decide({
          title: `Скарга #${r.id}`, description: r.reason,
          choices: REPORT_NEXT[r.status].map((st) => ({ value: st, label: REPORT_STATUS[st] })),
          onSubmit: (status, reason) => admin.decideReport(r.id, status, reason), done: run,
        }) } }, 'Розглянути') : '—')),
    });
    filter.addEventListener('change', run);
    run();
  },
  reviews(panel) {
    const run = () => pagedTable(panel, {
      columns: ['Коли', 'План', 'Оцінка', 'Текст', 'Стан', 'Дії'],
      empty: 'Відгуків для модерації немає.',
      fetchPage: (offset) => admin.reviews(pageParams(null, offset)),
      row: (r) => h('tr', {},
        h('td', {}, formatShortDate(r.created_at)), h('td', {}, h('a', { href: activityHref(r.activity_id) }, `#${r.activity_id}`)),
        h('td', {}, `${r.rating}★`), h('td', { class: 'cell-wrap' }, r.body || '—'),
        h('td', {}, r.hidden_at ? h('span', { class: 'badge' }, 'Приховано') : 'Видимий'),
        h('td', {}, h('button', { type: 'button', class: 'btn btn-secondary btn-sm', on: { click: () => decide({
          title: r.hidden_at ? 'Відновити відгук?' : 'Приховати відгук?',
          choices: [{ value: String(!r.hidden_at), label: r.hidden_at ? 'Відновити' : 'Приховати' }],
          onSubmit: (hidden, reason) => admin.setReviewHidden(r.id, hidden === 'true', reason), done: run,
        }) } }, r.hidden_at ? 'Відновити' : 'Приховати'))),
    });
    run();
  },
  plans(panel) {
    const run = () => pagedTable(panel, {
      columns: ['Назва', 'Організатор', 'Дата', 'Статус', 'Дії'],
      empty: 'Планів ще немає.',
      fetchPage: arrayPage((q) => admin.activities(q)),
      row: (a) => h('tr', {},
        h('td', {}, h('a', { href: activityHref(a.id) }, a.title)), h('td', {}, a.host?.name || ''), h('td', {}, formatShortDate(a.starts_at)),
        h('td', {}, a.status || 'open'),
        h('td', { class: 'action-row' },
          (a.status ?? 'open') === 'open' ? h('button', { type: 'button', class: 'btn btn-ghost btn-sm', on: { click: () => cancelWithReason(a, run) } }, icon('trash-2', 'icon icon-sm'), 'Скасувати') : null,
          a.visibility !== 'private' ? h('button', { type: 'button', class: 'btn btn-ghost btn-sm', on: { click: () => decide({
            title: `Видимість: ${a.title}`, description: 'Приховування прибирає картку з каталогу, історія зберігається.',
            choices: [{ value: 'true', label: 'Приховати картку' }, { value: 'false', label: 'Відновити картку' }],
            onSubmit: (hidden, reason) => admin.setActivityHidden(a.id, hidden === 'true', reason), done: run,
          }) } }, icon('eye-off', 'icon icon-sm'), 'Видимість') : null)),
    });
    run();
  },
  users(panel) {
    pagedTable(panel, {
      columns: ['Ім’я', 'Email', 'Роль', 'Статус', 'Створено', 'Дії'],
      empty: 'Користувачів ще немає.',
      fetchPage: arrayPage((q) => admin.users(q)),
      row: (u) => h('tr', {}, h('td', {}, h('a', { href: `/people?user=${u.id}` }, u.name)), h('td', {}, u.email),
        h('td', {}, h('span', { class: `badge${u.role === 'admin' ? ' badge-highlight' : ''}` }, u.role === 'admin' ? 'адмін' : 'користувач')),
        h('td', {}, u.status === 'suspended' ? h('span', { class: 'badge badge-danger' }, 'Заблоковано') : 'Активний'),
        h('td', {}, formatShortDate(u.created_at)),
        h('td', {}, u.role === 'admin' || u.id === getState().me?.id ? '—' : h('button', { type: 'button', class: 'btn btn-ghost btn-sm', on: { click: () => decide({
          title: u.status === 'suspended' ? `Відновити ${u.name}?` : `Заблокувати ${u.name}?`,
          description: u.status === 'suspended' ? 'Людина знову зможе входити.' : 'Усі сесії завершаться, вхід стане неможливим до відновлення.',
          choices: [{ value: u.status === 'suspended' ? 'active' : 'suspended', label: u.status === 'suspended' ? 'Відновити' : 'Заблокувати' }],
          onSubmit: (status, reason) => admin.setUserStatus(u.id, status, reason), done: () => tabRenderers.users(panel),
        }) } }, u.status === 'suspended' ? 'Відновити' : 'Заблокувати'))),
    });
  },
  async catalog(panel) {
    // FR-045: архівація замість видалення — старі звʼязки користувачів і планів лишаються цілісними.
    loading(panel, 'Завантажуємо довідники', 2);
    const data = await admin.catalog();
    doneLoading(panel);
    const block = (kind, title) => {
      const name = h('input', { class: 'input', name: 'name', required: true, minlength: 2, maxlength: 80, 'aria-label': `Нове значення: ${title}` });
      const add = h('form', { class: 'action-row', novalidate: true }, name, h('button', { type: 'submit', class: 'btn btn-secondary btn-sm' }, icon('plus', 'icon icon-sm'), 'Додати'));
      add.addEventListener('submit', async (e) => {
        e.preventDefault();
        const value = name.value.trim();
        if (value.length < 2) { name.focus(); return; }
        try { await admin.createCatalogItem(kind, value); toast('Додано'); tabRenderers.catalog(panel); } catch (error) { toastError(error.message); }
      });
      const row = (item) => {
        const toggle = h('button', { type: 'button', class: 'btn btn-ghost btn-sm' }, item.archived ? 'Повернути' : 'Архівувати', h('span', { class: 'visually-hidden' }, `: ${item.name}`));
        toggle.addEventListener('click', async () => {
          try { await admin.updateCatalogItem(kind, item.id, { archived: !item.archived }); tabRenderers.catalog(panel); } catch (error) { toastError(error.message); }
        });
        const rename = h('button', { type: 'button', class: 'btn btn-ghost btn-sm' }, icon('pencil', 'icon icon-sm'), 'Перейменувати', h('span', { class: 'visually-hidden' }, `: ${item.name}`));
        rename.addEventListener('click', () => decide({
          title: `Перейменувати «${item.name}»`, choices: [{ value: 'x', label: 'Перейменувати' }], fieldLabel: 'Нова назва', fieldHint: 'Від 2 до 80 символів.',
          onSubmit: (_, value) => admin.updateCatalogItem(kind, item.id, { name: value }), done: () => tabRenderers.catalog(panel),
        }));
        return h('tr', {}, h('td', {}, item.name), h('td', {}, item.archived ? h('span', { class: 'badge' }, 'Архів') : 'Активне'), h('td', { class: 'action-row' }, rename, toggle));
      };
      return h('section', { class: 'stack' }, h('h2', { class: 'h3' }, title), add,
        h('div', { class: 'table-wrap' }, h('table', {}, h('thead', {}, h('tr', {}, ['Назва', 'Стан', 'Дії'].map((t) => h('th', { scope: 'col' }, t)))), h('tbody', {}, data[kind].map(row)))));
    };
    mount(panel, h('div', { class: 'chart-grid' }, block('categories', 'Категорії'), block('interests', 'Інтереси')));
  },
  log(panel) {
    const decisions = h('div', {});
    const legacy = actionsLog();
    const accounts = h('div', {});
    mount(panel, h('div', { class: 'stack' }, h('h2', { class: 'h3' }, 'Рішення модерації'), decisions, h('h2', { class: 'h3' }, 'Дії з акаунтами'), accounts, legacy.section));
    pagedTable(accounts, {
      columns: ['Коли', 'Дія', 'Користувач', 'Причина'],
      empty: 'Акаунти не блокували.',
      fetchPage: (offset) => admin.accountActions(pageParams(null, offset)),
      row: (a) => h('tr', {}, h('td', {}, formatShortDate(a.created_at)), h('td', {}, a.action === 'suspend' ? 'Заблоковано' : 'Відновлено'),
        h('td', {}, h('a', { href: `/people?user=${a.user_id}` }, `#${a.user_id}`)), h('td', { class: 'cell-wrap' }, a.reason)),
    });
    pagedTable(decisions, {
      columns: ['Коли', 'Дія', 'Ціль', 'Причина'],
      empty: 'Рішень ще не було.',
      fetchPage: (offset) => admin.decisions(pageParams(null, offset)),
      row: (d) => h('tr', {}, h('td', {}, formatShortDate(d.created_at)), h('td', {}, DECISION_LABELS[d.action] || d.action),
        h('td', {}, d.activity_id ? h('a', { href: activityHref(d.activity_id) }, `План #${d.activity_id}`) : d.report_id ? `Скарга #${d.report_id}` : d.review_id ? `Відгук #${d.review_id}` : '—'),
        h('td', { class: 'cell-wrap' }, d.reason || '—')),
    });
    admin.actions(pageParams(null, 0)).then((data) => legacy.fill(data)).catch(() => {});
  },
};

export const adminPage = {
  title: 'Адмін-панель',
  render(container) {
    if (!getState().me) { signInGate(container, 'Адмін-панель', 'Увійди акаунтом адміністратора.'); return; }
    if (!isAdmin()) {
      container.append(h('section', { class: 'page container-narrow' }, emptyState({ iconName: 'lock', title: 'Доступ лише для адміністраторів', text: 'Якщо ти вважаєш, що це помилка, звернися до власника проєкту.', action: h('a', { class: 'btn btn-primary', href: '/' }, 'На головну'), headingLevel: 'h1' })));
      return;
    }
    const panel = h('div', { class: 'tab-panel', role: 'tabpanel', id: 'admin-panel', tabindex: '0' });
    const buttons = TABS.map((t, i) => h('button', { type: 'button', class: 'tab', role: 'tab', id: `admin-tab-${t.id}`, 'aria-controls': 'admin-panel', 'aria-selected': String(i === 0), tabindex: i === 0 ? '0' : '-1' }, t.label));
    const tablist = h('div', { class: 'tabs', role: 'tablist', 'aria-label': 'Розділи адмін-панелі' }, buttons);
    container.append(h('section', { class: 'page container', 'aria-labelledby': 'admin-title' },
      h('div', { class: 'page-head' }, h('div', {}, h('h1', { id: 'admin-title' }, 'Адмін-панель'))), tablist, panel));
    let active = 0;
    const show = async () => {
      panel.setAttribute('aria-labelledby', buttons[active].id);
      try { await tabRenderers[TABS[active].id](panel); } catch (error) { doneLoading(panel); mount(panel, errorState(error, show)); }
    };
    const select = (i, focus = true) => {
      active = i;
      buttons.forEach((b, j) => { b.setAttribute('aria-selected', String(j === i)); b.tabIndex = j === i ? 0 : -1; });
      if (focus) buttons[i].focus();
      show();
    };
    buttons.forEach((b, i) => b.addEventListener('click', () => select(i, false)));
    tablist.addEventListener('keydown', (e) => {
      const i = buttons.indexOf(document.activeElement);
      if (i < 0) return;
      if (e.key === 'ArrowRight') { e.preventDefault(); select((i + 1) % TABS.length); }
      if (e.key === 'ArrowLeft') { e.preventDefault(); select((i - 1 + TABS.length) % TABS.length); }
    });
    select(0, false);
  },
};
