// Повідомлення (/chats): групові чати планів і особисті чати з друзями.
//  * групові — GET /api/chats?include_restricted=true (картка плану може бути null після блокування організатора),
//    повідомлення /api/chats/{id}/messages; доступ — організатор і підтверджені учасники;
//  * особисті — GET/POST /api/chats/direct, повідомлення /api/chats/direct/{id}/messages; лише між друзями без блоку.
// Адреси: /chats?activity_id=ID (груповий), /chats?user_id=ID (особистий; відкривається POST /api/chats/direct).
// Коли сервер припиняє доступ (вихід із плану, видалення дружби, блок), читання дає 404 — розмова закривається.
// Оновлення — опитування раз на 8 с лише для відкритого й видимого чату. Текст повідомлень — тільки textContent.
import { h, icon, mount } from '../core/dom.js';
import { getState } from '../core/store.js';
import { chats as chatsApi } from '../api/endpoints.js';
import { isAborted } from '../api/client.js';
import { readPage } from '../api/pagination.js';
import { loading, doneLoading, emptyState, errorState } from '../components/states.js';
import { toastError } from '../components/toast.js';
import { formatDate, formatTime, initials, count } from '../core/format.js';
import { positiveInt } from '../core/url.js';
import { activityHref } from '../components/activity-card.js';
import { signInGate } from './gate.js';

const POLL_MS = 8000;

function messageItem(m, meId) {
  const mine = m.sender?.id === meId;
  return h('li', { class: `message${mine ? ' mine' : ''}`, dataset: { id: m.id } },
    mine ? null : h('span', { class: 'avatar avatar-sm', 'aria-hidden': 'true' }, initials(m.sender?.name)),
    h('div', { class: 'bubble' },
      h('p', { class: 'message-author' }, mine ? 'Ти' : m.sender?.name || ''),
      h('p', { class: 'message-body' }, m.body),
      h('time', { datetime: m.created_at }, formatTime(m.created_at))));
}

/** Уніфікований опис розмови для списку й кімнати. */
const groupRoom = (c) => ({
  key: `g${c.conversation_id}`,
  title: c.activity?.title || 'План недоступний',
  subtitle: c.activity ? `${formatDate(c.activity.starts_at)}, ${formatTime(c.activity.starts_at)} · ${count(c.activity.participant_count, ['учасник', 'учасники', 'учасників'])}` : 'Картка плану прихована',
  preview: c.last_message ? c.last_message.body : 'Повідомлень ще немає',
  link: c.activity ? h('a', { class: 'btn btn-secondary btn-sm', href: activityHref(c.activity.id) }, 'Деталі плану') : null,
  query: c.activity ? `activity_id=${c.activity.id}` : '',
  activityId: c.activity?.id ?? null,
  read: () => chatsApi.messages(c.conversation_id),
  send: (body) => chatsApi.send(c.conversation_id, body),
  markRead: (through) => chatsApi.markRead('group', c.conversation_id, through),
});
const directRoom = (c) => ({
  key: `d${c.conversation_id}`,
  title: c.name || 'Користувач',
  subtitle: 'Особистий чат',
  preview: 'Особисті повідомлення',
  link: h('a', { class: 'btn btn-secondary btn-sm', href: `/people?user=${c.user_id}` }, 'Профіль'),
  query: `user_id=${c.user_id}`,
  userId: c.user_id,
  read: () => chatsApi.directMessages(c.conversation_id),
  send: (body) => chatsApi.directSend(c.conversation_id, body),
  markRead: (through) => chatsApi.markRead('direct', c.conversation_id, through),
});

export function renderChatPage(container, ctx) {
  const { me } = getState();
  if (!me) { signInGate(container, 'Повідомлення', 'Увійди, щоб бачити чати планів і друзів.'); return undefined; }
  const listBox = h('div', { class: 'chat-list' });
  const room = h('section', { class: 'chat-room', 'aria-label': 'Розмова' });
  const layout = h('div', { class: 'chat-layout' }, h('nav', { class: 'chat-sidebar', 'aria-label': 'Чати' }, h('h2', { class: 'h3' }, 'Чати'), listBox), room);
  container.append(h('section', { class: 'page container', 'aria-labelledby': 'chats-title' },
    h('div', { class: 'page-head' }, h('div', {}, h('h1', { id: 'chats-title' }, 'Повідомлення'))),
    layout));

  let timer = null;
  let activeKey = null;
  let stopped = false;

  const openRoom = async (r) => {
    clearInterval(timer);
    activeKey = r.key;
    layout.classList.add('has-room');
    listBox.querySelectorAll('[aria-current]').forEach((el) => el.removeAttribute('aria-current'));
    listBox.querySelector(`[data-room="${r.key}"]`)?.setAttribute('aria-current', 'true');
    history.replaceState({}, '', r.query ? `/chats?${r.query}` : '/chats');

    const messages = h('ol', { class: 'messages', role: 'log', 'aria-live': 'polite', 'aria-label': `Повідомлення: ${r.title}` });
    const textarea = h('textarea', { class: 'textarea composer-input', name: 'body', rows: 1, maxlength: 2000, required: true, placeholder: 'Напиши повідомлення…', 'aria-label': 'Текст повідомлення' });
    const send = h('button', { type: 'submit', class: 'btn btn-primary btn-icon', 'aria-label': 'Надіслати' }, icon('send'));
    const composer = h('form', { class: 'composer', novalidate: true }, textarea, send);
    const back = h('button', { type: 'button', class: 'btn btn-ghost btn-sm chat-back', on: { click: () => { layout.classList.remove('has-room'); clearInterval(timer); activeKey = null; } } }, icon('arrow-left', 'icon icon-sm'), 'Усі чати');
    mount(room,
      h('header', { class: 'chat-head' }, back,
        h('div', {}, h('h2', { class: 'h3' }, r.title), h('p', { class: 'muted small' }, r.subtitle)),
        r.link),
      messages, composer);

    const closeRoom = (text) => {
      clearInterval(timer);
      composer.hidden = true;
      mount(messages, h('li', { class: 'chat-empty' }, icon('lock', 'icon icon-lg'), h('p', {}, text)));
    };
    let lastId = null;
    const refresh = async ({ initial = false } = {}) => {
      if (activeKey !== r.key || document.hidden) return;
      try {
        const rows = await r.read();
        if (activeKey !== r.key) return;
        const newest = rows.at(-1)?.id ?? null;
        if (!initial && newest === lastId) return;
        const atBottom = messages.scrollHeight - messages.scrollTop - messages.clientHeight < 80;
        if (!rows.length) {
          mount(messages, h('li', { class: 'chat-empty' }, icon('message-circle', 'icon icon-lg'), h('p', {}, r.userId ? 'Напиши першим(-ою).' : 'Тут поки тихо. Привітайся й домовся про деталі зустрічі.')));
        } else if (lastId == null || initial) {
          mount(messages, rows.map((m) => messageItem(m, me.id)));
        } else {
          const known = new Set([...messages.querySelectorAll('[data-id]')].map((el) => el.dataset.id));
          if (!messages.querySelector('[data-id]')) messages.replaceChildren();
          messages.append(...rows.filter((m) => !known.has(String(m.id))).map((m) => messageItem(m, me.id)));
        }
        // Стан прочитання (FR-037): підтверджуємо останнє показане повідомлення; курсор на сервері не йде назад.
        if (newest !== null && newest !== lastId) {
          r.markRead(newest).then(() => window.dispatchEvent(new CustomEvent('linkup:unread-changed'))).catch(() => {});
        }
        lastId = newest;
        if (initial || atBottom) messages.scrollTop = messages.scrollHeight;
      } catch (error) {
        if (isAborted(error)) return;
        if (error.status === 404 || error.status === 403) { closeRoom('Чат більше недоступний: доступ припинено.'); return; }
        if (initial) toastError(error.message);
      }
    };

    composer.addEventListener('submit', async (e) => {
      e.preventDefault();
      const body = textarea.value.trim();
      if (!body) { textarea.focus(); return; }
      send.disabled = true;
      try {
        await r.send(body);
        textarea.value = '';
        await refresh();
        messages.scrollTop = messages.scrollHeight;
      } catch (error) {
        if (error.status === 404 || error.status === 403) closeRoom('Чат більше недоступний: доступ припинено.');
        else toastError(error.message);
      } finally { send.disabled = false; if (!composer.hidden) textarea.focus(); }
    });
    textarea.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); composer.requestSubmit(); }
    });

    mount(messages, h('li', { class: 'chat-empty' }, h('p', { class: 'muted' }, 'Завантажуємо повідомлення…')));
    await refresh({ initial: true });
    if (!stopped && !composer.hidden) timer = setInterval(() => refresh(), POLL_MS);
  };

  const item = (r) => h('li', {},
    h('button', { type: 'button', class: 'chat-item', dataset: { room: r.key }, on: { click: () => openRoom(r) } },
      h('span', { class: 'avatar', 'aria-hidden': 'true' }, initials(r.title)),
      h('span', { class: 'chat-item-text' }, h('strong', {}, r.title), h('span', { class: 'muted small' }, r.preview))));

  const load = async () => {
    loading(listBox, 'Завантажуємо чати', 2);
    try {
      // Особистий чат з другом за ?user_id=ID: сервер ідемпотентно відкриває розмову між друзями.
      const wantedUser = positiveInt(ctx.query.get('user_id') || '');
      let opened = null;
      if (wantedUser) {
        try { opened = await chatsApi.openDirect(wantedUser); } catch (error) { toastError([404, 409, 422].includes(error.status) ? 'Особистий чат доступний лише з друзями.' : error.message); }
      }
      const [groups, direct] = await Promise.all([
        chatsApi.list(new URLSearchParams({ include_restricted: 'true' })),
        chatsApi.direct(new URLSearchParams({ limit: '50', offset: '0' })).then((d) => readPage(d).items),
      ]);
      doneLoading(listBox);
      const groupRooms = groups.map(groupRoom);
      const directRooms = direct.map(directRoom);
      if (!groupRooms.length && !directRooms.length) {
        mount(listBox, h('p', { class: 'muted small' }, 'Чат плану зʼявляється після підтвердження заявки, особистий — з друзями.'));
        layout.classList.add('has-room');
        mount(room, emptyState({ iconName: 'message-circle', title: 'Тут поки тихо', text: 'Подай заявку на план або додай друзів, щоб листуватися.', action: h('div', { class: 'action-row' }, h('a', { class: 'btn btn-primary', href: '/explore' }, 'Знайти план'), h('a', { class: 'btn btn-secondary', href: '/people' }, 'Знайти людей')) }));
        return;
      }
      mount(listBox,
        groupRooms.length ? h('div', { class: 'stack-xs' }, h('h3', { class: 'chat-group-title' }, 'Плани'), h('ul', { role: 'list' }, groupRooms.map(item))) : null,
        directRooms.length ? h('div', { class: 'stack-xs' }, h('h3', { class: 'chat-group-title' }, 'Друзі'), h('ul', { role: 'list' }, directRooms.map(item))) : null);
      const wantedActivity = positiveInt(ctx.query.get('activity_id') || '');
      const selected = (opened && directRooms.find((r) => r.key === `d${opened.conversation_id}`))
        || (wantedActivity && groupRooms.find((r) => r.activityId === wantedActivity))
        || (matchMedia('(min-width: 1024px)').matches ? groupRooms[0] || directRooms[0] : null);
      if (selected) openRoom(selected);
      else mount(room, emptyState({ iconName: 'message-circle', title: 'Обери чат', text: 'Розмови з учасниками планів і друзями.' }));
    } catch (error) {
      if (isAborted(error)) return;
      doneLoading(listBox);
      mount(listBox, errorState(error, load));
    }
  };
  load();
  return () => { stopped = true; clearInterval(timer); };
}

export const chatsPage = { title: 'Повідомлення', render: renderChatPage };
