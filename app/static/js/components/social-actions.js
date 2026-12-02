// Дії зі стосунками між людьми: дружба (запит, прийняття, відхилення, відкликання, видалення) і блокування.
// Стан визначається за GET /api/friendships і GET /api/me/blocks (relationTo у core/social-model.js).
import { h, icon } from '../core/dom.js';
import { friendships as friendshipsApi, blocks as blocksApi, reports as reportsApi } from '../api/endpoints.js';
import { confirmDialog, openDialog } from './dialog.js';
import { field, validate, showServerError, formError, submitButton, withBusy } from './form.js';
import { toast, toastError } from './toast.js';
import { relationTo } from '../core/social-model.js';
import { readPage } from '../api/pagination.js';

/**
 * Перша сторінка (до 50) дружби й блоків для визначення стану кнопок.
 * → { friendships, blocks, available }; available=false лише якщо списки не вдалося прочитати.
 */
export async function loadRelations() {
  const params = new URLSearchParams({ limit: '50', offset: '0' });
  const [f, b] = await Promise.all([friendshipsApi.list(params), blocksApi.list(params)]);
  return { friendships: readPage(f).items, blocks: readPage(b).items, available: true };
}

/** Оновлює локальний стан після успішної дії, щоб не перезавантажувати весь список. */
export function applyRelation(relations, userId, next) {
  relations.friendships = relations.friendships.filter((f) => f.user_id !== userId);
  relations.blocks = relations.blocks.filter((b) => b.user_id !== userId);
  if (next === 'friends') relations.friendships.push({ user_id: userId, status: 'accepted', outgoing: false });
  if (next === 'outgoing') relations.friendships.push({ user_id: userId, status: 'pending', outgoing: true });
  if (next === 'incoming') relations.friendships.push({ user_id: userId, status: 'pending', outgoing: false });
  if (next === 'blocked') relations.blocks.push({ user_id: userId });
}

const LABELS = { friends: ['Друзі', 'success'], outgoing: ['Запит надіслано', 'primary'], incoming: ['Хоче додати тебе', 'warning'], blocked: ['Заблоковано', 'danger'] };

/**
 * relationActions({ userId, name, relations, onChange(next) , compact }) → Node
 * Кнопки відповідають поточному стану; після дії викликається onChange з новим станом.
 */
export function relationActions({ userId, name, relations, onChange, compact = false }) {
  const relation = relationTo(userId, relations);
  const size = compact ? ' btn-sm' : '';
  const run = async (button, task, next, message) => {
    button.disabled = true;
    try {
      await task();
      applyRelation(relations, userId, next);
      toast(message);
      onChange?.(next);
    } catch (error) {
      toastError(error.message);
    } finally { button.disabled = false; }
  };
  const btn = (label, variant, iconName, handler) => {
    const b = h('button', { type: 'button', class: `btn btn-${variant}${size}` }, iconName ? icon(iconName, 'icon icon-sm') : null, label, h('span', { class: 'visually-hidden' }, `: ${name}`));
    b.addEventListener('click', () => handler(b));
    return b;
  };
  const block = btn('Заблокувати', 'ghost', 'ban', async (b) => {
    const ok = await confirmDialog({
      title: `Заблокувати ${name}?`,
      message: 'Ви перестанете бачити профілі й плани одне одного. Очікувані запити в друзі й заявки між вами скасуються, а дружба припиниться. Розблокувати можна в розділі «Друзі».',
      confirmLabel: 'Заблокувати', danger: true,
    });
    if (ok) run(b, () => blocksApi.add(userId), 'blocked', `${name} заблоковано`);
  });
  const actions = {
    none: [btn('Додати в друзі', 'primary', 'user-plus', (b) => run(b, () => friendshipsApi.request(userId), 'outgoing', 'Запит надіслано'))],
    outgoing: [btn('Скасувати запит', 'secondary', 'x', (b) => run(b, () => friendshipsApi.change(userId, 'withdraw'), 'none', 'Запит скасовано'))],
    incoming: [
      btn('Прийняти', 'primary', 'user-check', (b) => run(b, () => friendshipsApi.change(userId, 'accept'), 'friends', `${name} тепер у друзях`)),
      btn('Відхилити', 'secondary', 'user-x', (b) => run(b, () => friendshipsApi.change(userId, 'reject'), 'none', 'Запит відхилено')),
    ],
    friends: [btn('Видалити з друзів', 'ghost', 'user-x', async (b) => {
      const ok = await confirmDialog({ title: `Видалити ${name} з друзів?`, message: 'Додати знову можна буде новим запитом.', confirmLabel: 'Видалити', danger: true });
      if (ok) run(b, () => friendshipsApi.remove(userId), 'none', 'Видалено з друзів');
    })],
    blocked: [btn('Розблокувати', 'secondary', null, (b) => run(b, () => blocksApi.remove(userId), 'none', `${name} розблоковано`))],
  };
  const badge = LABELS[relation] ? h('span', { class: `badge badge-${LABELS[relation][1]}` }, LABELS[relation][0]) : null;
  // Особистий чат доступний лише між друзями (POST /api/chats/direct відкриває його ідемпотентно).
  const write = relation === 'friends' ? h('a', { class: `btn btn-secondary${size}`, href: `/chats?user_id=${userId}` }, icon('message-circle', 'icon icon-sm'), 'Написати', h('span', { class: 'visually-hidden' }, `: ${name}`)) : null;
  return h('div', { class: 'relation-actions' }, badge, write, actions[relation], relation === 'blocked' ? null : block);
}

/**
 * «Поскаржитися» (FR-042): target — { target_user_id } або { target_activity_id }. Причина 1–500 символів.
 * Повторна активна скарга на ту саму ціль → 409 duplicate_report з поясненням сервера.
 */
export function reportButton(target, what, { compact = true } = {}) {
  const button = h('button', { type: 'button', class: `btn btn-ghost${compact ? ' btn-sm' : ''}` }, icon('circle-alert', 'icon icon-sm'), 'Поскаржитися', h('span', { class: 'visually-hidden' }, `: ${what}`));
  button.addEventListener('click', () => {
    const reason = field({ label: 'Що сталося', name: 'reason', type: 'textarea', required: true, maxlength: 500, rows: 4, hint: 'Скаргу бачать лише адміністратори. Опиши порушення без зайвих персональних даних.' });
    const submit = submitButton('Надіслати скаргу', { variant: 'danger' });
    const cancel = h('button', { type: 'button', class: 'btn btn-secondary' }, 'Скасувати');
    const form = h('form', { class: 'stack', novalidate: true }, reason.el, formError(), h('div', { class: 'dialog-actions' }, cancel, submit));
    const { close } = openDialog({ title: `Скарга: ${what}`, body: [form] });
    cancel.addEventListener('click', close);
    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      form.elements.reason.value = form.elements.reason.value.trim();
      if (!validate(form)) return;
      try {
        await withBusy(submit, () => reportsApi.create({ ...target, reason: form.elements.reason.value }));
        close();
        toast('Скаргу надіслано. Адміністратори розглянуть її.');
      } catch (error) { showServerError(form, error); }
    });
  });
  return button;
}
