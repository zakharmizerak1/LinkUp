// Центр сповіщень (/notifications): GET /api/notifications (Page, фільтр unread=true), позначення прочитаним —
// PATCH /api/notifications/{event_id}. Подія містить лише ID джерел; імена людей підтягуються з дозволеного
// GET /api/users/{id}. Недоступний профіль (блок, приховування) показується без імені — нічого не вигадуємо.
import { h, icon, mount } from '../core/dom.js';
import { getState } from '../core/store.js';
import { notifications as api, users as usersApi } from '../api/endpoints.js';
import { readPage, pageParams } from '../api/pagination.js';
import { loadMore } from '../components/load-more.js';
import { loading, doneLoading, emptyState, errorState } from '../components/states.js';
import { toastError } from '../components/toast.js';
import { formatShortDate, formatTime } from '../core/format.js';
import { activityHref } from '../components/activity-card.js';
import { notificationText } from '../core/social-model.js';
import { signInGate } from './gate.js';

/** Куди веде сповіщення: розмова, план, профіль автора або друзі. */
function targetOf(n) {
  if (n.kind === 'direct_message' && n.actor_id) return `/chats?user_id=${n.actor_id}`;
  if (n.kind === 'group_message' && n.activity_id) return `/chats?activity_id=${n.activity_id}`;
  if (n.kind.startsWith('friend_')) return '/friends';
  if (n.kind === 'review_received') return `/people?user=${getState().me?.id}`;
  if (n.activity_id) return activityHref(n.activity_id);
  return null;
}

export const notificationsPage = {
  title: 'Сповіщення',
  render(container) {
    if (!getState().me) { signInGate(container, 'Сповіщення', 'Увійди, щоб бачити сповіщення.'); return; }
    const onlyUnread = h('input', { type: 'checkbox', id: 'only-unread' });
    const list = h('div', {});
    container.append(h('section', { class: 'page container-narrow', 'aria-labelledby': 'notif-title' },
      h('div', { class: 'page-head' }, h('div', {}, h('h1', { id: 'notif-title' }, 'Сповіщення')),
        h('label', { class: 'checkbox', for: 'only-unread' }, onlyUnread, 'Лише непрочитані')),
      list));

    const names = new Map();
    const nameOf = async (id) => {
      if (!id) return null;
      if (!names.has(id)) names.set(id, usersApi.get(id).then((u) => u.name).catch(() => null));
      return names.get(id);
    };

    const item = async (n) => {
      const actor = await nameOf(n.actor_id);
      const href = targetOf(n);
      const unread = !n.read_at;
      const markButton = unread ? h('button', { type: 'button', class: 'btn btn-ghost btn-sm' }, icon('check', 'icon icon-sm'), 'Прочитано') : null;
      const li = h('li', { class: `card notification${unread ? ' is-unread' : ''}` },
        h('span', { class: 'notification-dot', 'aria-hidden': 'true' }),
        h('div', { class: 'stack-xs notification-main' },
          href ? h('a', { href }, notificationText(n.kind, actor)) : h('span', {}, notificationText(n.kind, actor)),
          h('span', { class: 'muted small' }, `${formatShortDate(n.created_at)}, ${formatTime(n.created_at)}${unread ? ' · нове' : ''}`)),
        markButton);
      const mark = async () => {
        if (!li.classList.contains('is-unread')) return;
        try {
          await api.markRead(n.event_id);
          li.classList.remove('is-unread');
          markButton?.remove();
          window.dispatchEvent(new CustomEvent('linkup:unread-changed'));
        } catch (error) { toastError(error.message); }
      };
      markButton?.addEventListener('click', mark);
      li.querySelector('a')?.addEventListener('click', () => { mark(); });
      return li;
    };

    const load = async () => {
      loading(list, 'Завантажуємо сповіщення', 3);
      const fetchPage = (offset) => {
        const params = pageParams(null, offset);
        if (onlyUnread.checked) params.set('unread', 'true');
        return api.list(params);
      };
      try {
        const first = readPage(await fetchPage(0));
        const ul = h('ul', { class: 'notification-list', role: 'list' }, await Promise.all(first.items.map(item)));
        doneLoading(list);
        const more = loadMore({ fetchPage, append: async (items) => ul.append(...await Promise.all(items.map(item))) });
        more.setNext(first.next);
        mount(list, first.items.length ? h('div', { class: 'stack' }, ul, more.node)
          : emptyState({ iconName: 'bell', title: onlyUnread.checked ? 'Усе прочитано' : 'Сповіщень поки немає', text: 'Тут зʼявляться заявки, запрошення, повідомлення, запити в друзі й відгуки.', headingLevel: 'h2' }));
      } catch (error) {
        doneLoading(list);
        mount(list, errorState(error, load));
      }
    };
    onlyUnread.addEventListener('change', load);
    load();
  },
};
