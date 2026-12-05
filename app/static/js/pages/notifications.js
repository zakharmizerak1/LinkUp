// Сповіщення. Про заявки їх створює тригер notify_on_request у БД, про дружбу — сервер.
import { h, mount } from '../core/dom.js';
import { formatShortDate, formatTime } from '../core/format.js';
import { api } from '../api.js';
import { activityHref } from '../components/activity-card.js';
import { loading, doneLoading, emptyState, errorState } from '../components/states.js';
import { requireUser } from './gate.js';

const TEXT = {
  new_request: 'подає заявку на твій план',
  request_accepted: 'приймає твою заявку на план',
  request_rejected: 'відхиляє твою заявку на план',
  friend_request: 'хоче додати тебе в друзі',
  friend_accepted: 'приймає твій запит у друзі',
};

function item(n) {
  const link = n.activity ? h('a', { href: activityHref(n.activity.id) }, `«${n.activity.title}»`)
    : n.actor ? h('a', { href: n.kind === 'friend_request' ? '/friends' : `/people/${n.actor.id}` }, 'Переглянути') : null;
  return h('li', { class: `notification${n.read ? '' : ' is-unread'}` },
    n.read ? null : h('span', { class: 'notification-dot', 'aria-label': 'Нове' }),
    h('div', { class: 'stack-xs notification-main' },
      h('p', {}, h('strong', {}, n.actor?.name || 'Організатор'), ` ${TEXT[n.kind] || ''} `, link),
      h('time', { class: 'muted small', datetime: n.created_at }, `${formatShortDate(n.created_at)}, ${formatTime(n.created_at)}`)));
}

export const notificationsPage = {
  title: 'Сповіщення',
  render(container) {
    if (!requireUser(container, 'Сповіщення')) return;
    const body = h('div', {});
    container.append(h('section', { class: 'page container-narrow', 'aria-labelledby': 'notifications-title' },
      h('div', { class: 'page-head' }, h('h1', { id: 'notifications-title' }, 'Сповіщення')), body));
    const load = async () => {
      loading(body, 'Завантажуємо сповіщення', 2);
      try {
        const list = await api('/notifications');
        doneLoading(body);
        mount(body, list.length
          ? h('ul', { class: 'notification-list', role: 'list' }, list.map(item))
          : emptyState({ iconName: 'bell', title: 'Сповіщень немає', text: 'Тут з’являться заявки на твої плани й запити в друзі.' }));
        // Переглянуті — позначаємо прочитаними й оновлюємо лічильник у шапці.
        if (list.some((n) => !n.read)) {
          await api('/notifications/read', { method: 'POST' });
          window.dispatchEvent(new CustomEvent('linkup:unread-changed'));
        }
      } catch (error) {
        doneLoading(body);
        mount(body, errorState(error, load));
      }
    };
    load();
  },
};
