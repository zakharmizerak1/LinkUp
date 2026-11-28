// Групові чати планів (/chats?activity_id=ID). Доступ перевіряє сервер (організатор і підтверджені учасники).
// Оновлення — опитування раз на 8 с лише для відкритого й видимого чату; нові повідомлення додаються в кінець,
// прокрутка вниз — лише якщо користувач уже був унизу. Текст повідомлень — тільки textContent.
import { h, icon, mount } from '../core/dom.js';
import { getState } from '../core/store.js';
import { chats as chatsApi } from '../api/endpoints.js';
import { isAborted } from '../api/client.js';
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

export function renderChatPage(container, ctx) {
  const { me } = getState();
  if (!me) { signInGate(container, 'Повідомлення', 'Увійди, щоб бачити чати своїх планів.'); return undefined; }
  const listBox = h('div', { class: 'chat-list' });
  const room = h('section', { class: 'chat-room', 'aria-label': 'Розмова' });
  const layout = h('div', { class: 'chat-layout' }, h('nav', { class: 'chat-sidebar', 'aria-label': 'Чати' }, h('h2', { class: 'h3' }, 'Чати'), listBox), room);
  container.append(h('section', { class: 'page container', 'aria-labelledby': 'chats-title' },
    h('div', { class: 'page-head' }, h('div', {}, h('h1', { id: 'chats-title' }, 'Повідомлення'))),
    layout));

  let timer = null;
  let activeId = null;
  let stopped = false;

  const openRoom = async (chat) => {
    clearInterval(timer);
    activeId = chat.conversation_id;
    layout.classList.add('has-room');
    listBox.querySelectorAll('[aria-current]').forEach((el) => el.removeAttribute('aria-current'));
    listBox.querySelector(`[data-conversation="${chat.conversation_id}"]`)?.setAttribute('aria-current', 'true');
    history.replaceState({}, '', `/chats?activity_id=${chat.activity.id}`);

    const messages = h('ol', { class: 'messages', role: 'log', 'aria-live': 'polite', 'aria-label': `Повідомлення: ${chat.activity.title}` });
    const textarea = h('textarea', { class: 'textarea composer-input', name: 'body', rows: 1, maxlength: 2000, required: true, placeholder: 'Напиши повідомлення…', 'aria-label': 'Текст повідомлення' });
    const send = h('button', { type: 'submit', class: 'btn btn-primary btn-icon', 'aria-label': 'Надіслати' }, icon('send'));
    const composer = h('form', { class: 'composer', novalidate: true }, textarea, send);
    const back = h('button', { type: 'button', class: 'btn btn-ghost btn-sm chat-back', on: { click: () => { layout.classList.remove('has-room'); clearInterval(timer); activeId = null; } } }, icon('arrow-left', 'icon icon-sm'), 'Усі чати');
    mount(room,
      h('header', { class: 'chat-head' }, back,
        h('div', {}, h('h2', { class: 'h3' }, chat.activity.title),
          h('p', { class: 'muted small' }, `${formatDate(chat.activity.starts_at)}, ${formatTime(chat.activity.starts_at)} · ${count(chat.activity.participant_count, ['учасник', 'учасники', 'учасників'])}`)),
        h('a', { class: 'btn btn-secondary btn-sm', href: activityHref(chat.activity.id) }, 'Деталі плану')),
      messages, composer);

    let lastId = null;
    const refresh = async ({ initial = false } = {}) => {
      if (activeId !== chat.conversation_id || document.hidden) return;
      try {
        const rows = await chatsApi.messages(chat.conversation_id);
        if (activeId !== chat.conversation_id) return;
        const newest = rows.at(-1)?.id ?? null;
        if (!initial && newest === lastId) return;
        const atBottom = messages.scrollHeight - messages.scrollTop - messages.clientHeight < 80;
        if (!rows.length) {
          mount(messages, h('li', { class: 'chat-empty' }, icon('message-circle', 'icon icon-lg'), h('p', {}, 'Тут поки тихо. Привітайся й домовся про деталі зустрічі.')));
        } else if (lastId == null || initial) {
          mount(messages, rows.map((m) => messageItem(m, me.id)));
        } else {
          const known = new Set([...messages.querySelectorAll('[data-id]')].map((el) => el.dataset.id));
          const fresh = rows.filter((m) => !known.has(String(m.id)));
          if (!messages.querySelector('[data-id]')) messages.replaceChildren();
          messages.append(...fresh.map((m) => messageItem(m, me.id)));
        }
        lastId = newest;
        if (initial || atBottom) messages.scrollTop = messages.scrollHeight;
      } catch (error) {
        if (isAborted(error)) return;
        if (error.status === 404) { clearInterval(timer); mount(messages, h('li', { class: 'chat-empty' }, h('p', {}, 'Чат недоступний.'))); return; }
        if (initial) toastError(error.message);
      }
    };

    composer.addEventListener('submit', async (e) => {
      e.preventDefault();
      const body = textarea.value.trim();
      if (!body) { textarea.focus(); return; }
      send.disabled = true;
      try {
        await chatsApi.send(chat.conversation_id, body);
        textarea.value = '';
        await refresh();
        messages.scrollTop = messages.scrollHeight;
      } catch (error) { toastError(error.message); } finally { send.disabled = false; textarea.focus(); }
    });
    textarea.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); composer.requestSubmit(); }
    });

    mount(messages, h('li', { class: 'chat-empty' }, h('p', { class: 'muted' }, 'Завантажуємо повідомлення…')));
    await refresh({ initial: true });
    if (!stopped) timer = setInterval(() => refresh(), POLL_MS);
  };

  const load = async () => {
    loading(listBox, 'Завантажуємо чати', 2);
    try {
      const chats = await chatsApi.list();
      doneLoading(listBox);
      if (!chats.length) {
        mount(listBox, h('p', { class: 'muted small' }, 'Чат з’являється, коли організатор приймає твою заявку.'));
        layout.classList.add('has-room');
        mount(room, emptyState({ iconName: 'message-circle', title: 'Тут поки тихо', text: 'Подай заявку на план або створи власний. Після підтвердження відкриється чат.', action: h('a', { class: 'btn btn-primary', href: '/explore' }, 'Знайти план') }));
        return;
      }
      mount(listBox, h('ul', { role: 'list' }, chats.map((c) => h('li', {},
        h('button', { type: 'button', class: 'chat-item', dataset: { conversation: c.conversation_id }, on: { click: () => openRoom(c) } },
          h('span', { class: 'avatar', 'aria-hidden': 'true' }, initials(c.activity.title)),
          h('span', { class: 'chat-item-text' },
            h('strong', {}, c.activity.title),
            h('span', { class: 'muted small' }, c.last_message ? c.last_message.body : 'Повідомлень ще немає')))))));
      const wanted = positiveInt(ctx.query.get('activity_id') || '');
      const selected = chats.find((c) => c.activity.id === wanted) || (matchMedia('(min-width: 1024px)').matches ? chats[0] : null);
      if (selected) openRoom(selected);
      else mount(room, emptyState({ iconName: 'message-circle', title: 'Обери чат', text: 'Розмови з учасниками твоїх планів.' }));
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
