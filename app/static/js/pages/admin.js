// Адмінпанель: статистика (представлення v_admin_stats), блокування користувачів,
// видалення активностей, довідники категорій та інтересів. Права перевіряє сервер.
import { h, mount } from '../core/dom.js';
import { getState, setState } from '../core/store.js';
import { formatShortDate } from '../core/format.js';
import { api, query } from '../api.js';
import { loading, doneLoading, emptyState, errorState } from '../components/states.js';
import { confirmDialog, openDialog } from '../components/dialog.js';
import { toast, toastError } from '../components/toast.js';
import { activityHref } from '../components/activity-card.js';
import { requireUser } from './gate.js';

const STATS = [
  ['users_total', 'Користувачів'], ['users_blocked', 'Заблоковано'],
  ['activities_total', 'Планів'], ['activities_upcoming', 'Майбутніх'],
  ['requests_pending', 'Заявок чекає'], ['requests_accepted', 'Заявок прийнято'],
  ['friendships_total', 'Пар друзів'], ['messages_total', 'Повідомлень'],
];

/** Секція, що сама завантажує дані: render(data, reload) повертає вміст. */
function section(id, title, path, render) {
  const body = h('div', {});
  const load = async () => {
    loading(body, title, 1);
    try {
      const data = await api(typeof path === 'function' ? path() : path);
      doneLoading(body);
      mount(body, render(data, load));
    } catch (error) {
      doneLoading(body);
      mount(body, errorState(error, load, { headingLevel: 'h3' }));
    }
  };
  load();
  return { node: h('section', { class: 'stack', 'aria-labelledby': id }, h('h2', { id, class: 'h3' }, title), body), load };
}

function actionButton(label, className, action, done, confirmText) {
  const button = h('button', { type: 'button', class: className }, label);
  button.addEventListener('click', async () => {
    if (confirmText && !(await confirmDialog({ title: label, message: confirmText, confirmLabel: label, danger: true }))) return;
    button.disabled = true;
    try { await action(); done(); } catch (error) { toastError(error.message); button.disabled = false; }
  });
  return button;
}

const table = (headers, rows) => h('div', { class: 'table-wrap' }, h('table', {},
  h('thead', {}, h('tr', {}, headers.map((x) => h('th', { scope: 'col' }, x)))),
  h('tbody', {}, rows)));

function usersSection(reloadStats) {
  const search = h('input', { class: 'input', type: 'search', id: 'admin-q', maxlength: 100, placeholder: 'Ім’я або email' });
  const users = section('users-title', 'Користувачі', () => `/admin/users${query({ q: search.value.trim() })}`, (list, reload) => (list.length
    ? table(['Ім’я', 'Email', 'Роль', 'Зареєстровано', ''], list.map((u) => h('tr', {},
      h('td', {}, h('a', { href: `/people/${u.id}` }, u.name)),
      h('td', { class: 'cell-wrap' }, u.email),
      h('td', {}, u.role === 'admin' ? 'адмін' : 'користувач', u.is_blocked ? h('span', { class: 'badge badge-danger' }, ' заблоковано') : null),
      h('td', { class: 'tabular' }, formatShortDate(u.created_at)),
      h('td', {}, u.role === 'admin' ? null : actionButton(u.is_blocked ? 'Розблокувати' : 'Заблокувати', 'btn btn-secondary btn-sm',
        () => api(`/admin/users/${u.id}`, { method: 'PATCH', body: { is_blocked: !u.is_blocked } }),
        () => { reload(); reloadStats(); }, u.is_blocked ? null : 'Користувач вийде з усіх пристроїв і не зможе увійти.')))))
    : emptyState({ iconName: 'users', title: 'Нікого не знайдено', headingLevel: 'h3' })));
  let timer;
  search.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(users.load, 300); });
  users.node.insertBefore(h('div', { class: 'field' }, h('label', { class: 'field-label', for: 'admin-q' }, 'Пошук'), search), users.node.lastChild);
  return users.node;
}

function activitiesSection(reloadStats) {
  return section('activities-title', 'Плани', '/admin/activities', (list, reload) => (list.length
    ? table(['Назва', 'Організатор', 'Дата', 'Статус', 'Учасники', ''], list.map((a) => h('tr', {},
      h('td', {}, h('a', { href: activityHref(a.id) }, a.title)),
      h('td', {}, a.host),
      h('td', { class: 'tabular' }, formatShortDate(a.starts_at)),
      h('td', {}, a.status === 'open' ? 'відкритий' : 'завершений'),
      h('td', { class: 'tabular' }, `${a.participants} / ${a.max_participants}`),
      h('td', {}, actionButton('Видалити', 'btn btn-ghost btn-sm', () => api(`/admin/activities/${a.id}`, { method: 'DELETE' }),
        () => { reload(); reloadStats(); }, `План «${a.title}» і всі заявки буде видалено.`)))))
    : emptyState({ iconName: 'calendar', title: 'Планів немає', headingLevel: 'h3' }))).node;
}

/** Довідник категорій або інтересів: додати, перейменувати, видалити. */
function catalogSection(kind, title) {
  const refreshLookups = async () => setState({ [kind]: await api(`/${kind}`) });
  const rename = (item, reload) => {
    const input = h('input', { class: 'input', id: `rename-${kind}`, value: item.name, minlength: 2, maxlength: 60, required: true });
    const save = h('button', { type: 'submit', class: 'btn btn-primary' }, 'Зберегти');
    const form = h('form', { class: 'stack' }, h('label', { class: 'field-label', for: `rename-${kind}` }, 'Нова назва'), input, save);
    const { close } = openDialog({ title: `Перейменувати «${item.name}»`, body: [form] });
    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      try {
        await api(`/admin/${kind}/${item.id}`, { method: 'PATCH', body: { name: input.value.trim() } });
        close(); reload(); refreshLookups();
      } catch (error) { toastError(error.message); }
    });
  };
  const add = h('input', { class: 'input', id: `add-${kind}`, minlength: 2, maxlength: 60, required: true, placeholder: 'Назва' });
  const addForm = h('form', { class: 'action-row' }, h('label', { class: 'visually-hidden', for: `add-${kind}` }, 'Нова назва'), add,
    h('button', { type: 'submit', class: 'btn btn-secondary btn-sm' }, 'Додати'));
  const catalog = section(`${kind}-title`, title, `/${kind}`, (list, reload) => h('ul', { class: 'person-list', role: 'list' },
    list.map((item) => h('li', { class: 'person-row' }, h('span', { class: 'person-row-main' }, item.name),
      h('button', { type: 'button', class: 'btn btn-ghost btn-sm', on: { click: () => rename(item, reload) } }, 'Перейменувати'),
      actionButton('Видалити', 'btn btn-ghost btn-sm', () => api(`/admin/${kind}/${item.id}`, { method: 'DELETE' }),
        () => { reload(); refreshLookups(); }, 'Видалити можна лише те, що ніде не використовується.')))));
  addForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    const name = add.value.trim();
    if (name.length < 2) return;
    try {
      await api(`/admin/${kind}`, { method: 'POST', body: { name } });
      add.value = '';
      toast('Додано');
      catalog.load(); refreshLookups();
    } catch (error) { toastError(error.message); }
  });
  catalog.node.append(addForm);
  return catalog.node;
}

export const adminPage = {
  title: 'Адмінпанель',
  render(container) {
    if (!requireUser(container, 'Адмінпанель')) return;
    if (getState().me.role !== 'admin') {
      container.append(h('section', { class: 'page container-narrow' }, errorState({ status: 403, message: 'Ця сторінка доступна лише адміністраторам.' }, null, { headingLevel: 'h1' })));
      return;
    }
    const stats = section('stats-title', 'Статистика', '/admin/stats', (data) => h('dl', { class: 'stats' },
      STATS.map(([key, label]) => h('div', { class: 'stat' }, h('dt', {}, label), h('dd', { class: 'stat-value tabular' }, String(data[key]))))));
    container.append(h('section', { class: 'page container stack', 'aria-labelledby': 'admin-title' },
      h('div', { class: 'page-head' }, h('h1', { id: 'admin-title' }, 'Адмінпанель')),
      stats.node, usersSection(stats.load), activitiesSection(stats.load),
      h('div', { class: 'chart-grid' }, catalogSection('categories', 'Категорії'), catalogSection('interests', 'Інтереси'))));
  },
};
