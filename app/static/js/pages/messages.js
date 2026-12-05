// Особисті повідомлення (/messages, /messages/ID). Писати можна лише друзям — це перевіряє сервер.
// Нові повідомлення підтягуються опитуванням раз на 8 секунд, поки діалог відкритий.
import { h, icon, mount } from '../core/dom.js';
import { getState } from '../core/store.js';
import { navigate } from '../core/router.js';
import { formatTime, formatShortDate } from '../core/format.js';
import { api } from '../api.js';
import { avatar } from '../components/avatar.js';
import { emptyState, errorState } from '../components/states.js';
import { toastError } from '../components/toast.js';
import { requireUser } from './gate.js';

const POLL_MS = 8000;

function messageItem(message, partner) {
  const mine = message.sender_id === getState().me.id;
  return h('li', { class: `message${mine ? ' mine' : ''}` },
    mine ? null : avatar(partner, 'sm'),
    h('div', { class: 'bubble' },
      h('p', { class: 'message-author' }, mine ? 'Ти' : partner.name),
      h('p', { class: 'message-body' }, message.body),
      h('time', { datetime: message.created_at }, `${formatShortDate(message.created_at)}, ${formatTime(message.created_at)}`)));
}

function conversationList(box, activeId) {
  const load = async () => {
    try {
      const conversations = await api('/messages');
      if (!conversations.length) {
        mount(box, h('p', { class: 'muted small' }, 'Діалогів ще немає. Напиши комусь із друзів.'), h('a', { class: 'btn btn-secondary btn-sm', href: '/friends' }, 'До друзів'));
        return;
      }
      mount(box, h('div', { class: 'chat-list' }, h('ul', { role: 'list' }, conversations.map((c) => h('li', {},
        h('a', { class: 'chat-item', href: `/messages/${c.user.id}`, 'aria-current': c.user.id === activeId ? 'true' : null },
          avatar(c.user, 'sm'),
          h('span', { class: 'chat-item-text' },
            h('strong', {}, c.user.name, c.unread ? ` (${c.unread})` : ''),
            h('span', { class: 'muted small' }, c.last_message.body))))))));
    } catch (error) {
      mount(box, errorState(error, load, { headingLevel: 'h3' }));
    }
  };
  load();
}

function openConversation(room, partnerId) {
  const messages = h('ol', { class: 'messages', role: 'log', 'aria-live': 'polite', 'aria-label': 'Повідомлення' });
  const textarea = h('textarea', { class: 'textarea composer-input', name: 'body', rows: 1, maxlength: 2000, required: true, placeholder: 'Напиши повідомлення…', 'aria-label': 'Текст повідомлення' });
  const send = h('button', { type: 'submit', class: 'btn btn-primary btn-icon', 'aria-label': 'Надіслати' }, icon('send'));
  const composer = h('form', { class: 'composer', novalidate: true }, textarea, send);
  const head = h('header', { class: 'chat-head' });
  const notice = h('p', { class: 'muted small', role: 'status', hidden: true });
  let lastId;
  let timer;

  // Позначаємо прочитаними лише вхідні повідомлення, які вже намальовані на екрані:
  // сервер отримує id останнього з них і не зачепить те, що прийде пізніше.
  const markRead = async (list) => {
    const upTo = list.filter((m) => m.sender_id === partnerId && !m.read).at(-1)?.id;
    if (!upTo) return;
    await api(`/messages/${partnerId}/read`, { method: 'POST', body: { up_to_id: upTo } });
    window.dispatchEvent(new CustomEvent('linkup:unread-changed'));
  };

  const draw = (data) => {
    mount(head,
      h('a', { class: 'btn btn-ghost btn-sm chat-back', href: '/messages' }, icon('arrow-left', 'icon icon-sm'), 'Усі діалоги'),
      avatar(data.user, 'sm'),
      h('div', {}, h('h2', { class: 'h3' }, h('a', { href: `/people/${data.user.id}` }, data.user.name))));
    composer.hidden = !data.can_write;
    const newest = data.messages.at(-1)?.id ?? null;
    if (newest === lastId) return; // нічого нового — не перемальовуємо
    lastId = newest;
    mount(messages, data.messages.length
      ? data.messages.map((m) => messageItem(m, data.user))
      : h('li', { class: 'chat-empty' }, h('p', {}, data.can_write ? 'Напиши перше повідомлення.' : 'Повідомлень немає.')));
    if (!data.can_write) messages.append(h('li', { class: 'chat-empty' }, icon('lock', 'icon'), h('p', {}, 'Писати можна лише друзям.')));
    messages.scrollTop = messages.scrollHeight;
  };

  const refresh = async () => {
    if (document.hidden) return;
    try {
      const data = await api(`/messages/${partnerId}`);
      notice.hidden = true;
      draw(data);
      await markRead(data.messages);
    } catch (error) {
      if (lastId === undefined && error.status === 404) {
        // Такої людини немає — розмову не відкриваємо й опитування зупиняємо.
        clearInterval(timer);
        mount(room, errorState(error, null, { headingLevel: 'h2' }));
        return;
      }
      // Тимчасова помилка (мережа, сервер) не руйнує розмову: наступне опитування спробує ще раз.
      notice.textContent = `${error.message} Спробуємо ще раз за кілька секунд.`;
      notice.hidden = false;
    }
  };

  composer.addEventListener('submit', async (e) => {
    e.preventDefault();
    const body = textarea.value.trim();
    if (!body) return;
    send.disabled = true;
    try {
      await api(`/messages/${partnerId}`, { method: 'POST', body: { body } });
      textarea.value = '';
      await refresh();
    } catch (error) {
      toastError(error.message);
    } finally {
      send.disabled = false;
      textarea.focus();
    }
  });
  textarea.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); composer.requestSubmit(); } });

  mount(room, head, messages, notice, composer);
  refresh();
  timer = setInterval(refresh, POLL_MS);
  return () => clearInterval(timer);
}

export const messagesPage = {
  title: 'Повідомлення',
  render(container, ctx) {
    if (!requireUser(container, 'Повідомлення')) return undefined;
    const partnerId = ctx.params.id ? Number(ctx.params.id) : null;
    if (partnerId === getState().me.id) { navigate('/messages', { replace: true }); return undefined; }
    const listBox = h('div', {});
    const room = h('section', { class: 'chat-room', 'aria-label': 'Розмова' });
    container.append(h('section', { class: 'page container', 'aria-labelledby': 'messages-title' },
      h('div', { class: 'page-head' }, h('h1', { id: 'messages-title' }, 'Повідомлення')),
      h('div', { class: `chat-layout${partnerId ? ' has-room' : ''}` },
        h('nav', { class: 'chat-sidebar', 'aria-label': 'Діалоги' }, h('h2', { class: 'h3' }, 'Діалоги'), listBox), room)));
    conversationList(listBox, partnerId);
    if (!partnerId) {
      mount(room, emptyState({ iconName: 'message-circle', title: 'Обери діалог', text: 'Повідомлення можна писати лише друзям.' }));
      return undefined;
    }
    return openConversation(room, partnerId);
  },
};
