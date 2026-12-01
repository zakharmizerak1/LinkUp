// Картка плану. Уся картка — одне посилання на деталі (/activities/ID).
// Приватність (SEC-004): у картці немає імен учасників і точного місця — лише місто, категорія, час і кількість.
import { noteActivityShape } from './activity-form.js';
import { h, icon } from '../core/dom.js';
import { count, dateStamp, formatTime, formatDate, initials } from '../core/format.js';

/** Канонічна пряма адреса плану; сервер віддає для неї index.html (GET /activities/{id}). */
export const activityHref = (id) => `/activities/${encodeURIComponent(id)}`;

/** Чи може глядач бачити склад і точне місце (організатор або підтверджений учасник). Сервер має застосовувати те саме. */
export function canSeeDetails(activity, me) {
  // Сервер сам вирішує, кому віддати приватні поля (H-01); `details_visible` — його відповідь.
  if (typeof activity.details_visible === 'boolean') return Boolean(me) && activity.details_visible;
  return Boolean(me && (activity.host?.id === me.id || activity.my_request_status === 'accepted'));
}

export function spotsLabel(activity) {
  if (activity.status && activity.status !== 'open') return null;
  return activity.spots_left > 0 ? count(activity.spots_left, ['вільне місце', 'вільні місця', 'вільних місць']) : 'Місць немає';
}

export function activityCard(activity, { headingLevel = 'h3' } = {}) {
  noteActivityShape(activity);
  const stamp = dateStamp(activity.starts_at);
  const spots = spotsLabel(activity);
  const full = activity.spots_left <= 0;
  return h('article', { class: 'card activity-card' },
    h('div', { class: 'activity-card-head' },
      h('div', { class: 'date-stamp', 'aria-hidden': 'true' },
        h('span', { class: 'dow' }, stamp.dow), h('span', { class: 'day' }, stamp.day), h('span', { class: 'mon' }, stamp.mon)),
      h('div', { class: 'stack', style: null },
        h('span', { class: 'badge' }, activity.category?.name || 'План'),
        h(headingLevel, {}, h('a', { href: activityHref(activity.id) }, activity.title)))),
    activity.description ? h('p', { class: 'desc' }, activity.description) : null,
    h('div', { class: 'activity-card-meta' },
      h('span', {}, icon('calendar', 'icon icon-sm'), h('span', { class: 'visually-hidden' }, 'Коли: '), `${formatDate(activity.starts_at)}, ${formatTime(activity.starts_at)}`),
      h('span', {}, icon('map-pin', 'icon icon-sm'), h('span', { class: 'visually-hidden' }, 'Де: '), activity.city)),
    h('div', { class: 'activity-card-foot' },
      h('span', { class: 'host' },
        h('span', { class: 'avatar avatar-sm', 'aria-hidden': 'true' }, initials(activity.host?.name)),
        h('span', {}, h('span', { class: 'visually-hidden' }, 'Організатор: '), activity.host?.name || '')),
      spots ? h('span', { class: `badge ${full ? 'badge-danger' : 'badge-success'}` }, icon(full ? 'lock' : 'users', 'icon icon-sm'), spots) : null));
}

/** Доступні плани — першими, повні — наприкінці; у межах групи порядок сервера (за часом). */
export function sortAvailableFirst(items, preferredCategoryIds = []) {
  const preferred = new Set(preferredCategoryIds);
  return items
    .map((item, index) => ({ item, index }))
    .sort((a, b) => (Number(a.item.spots_left <= 0) - Number(b.item.spots_left <= 0))
      || (Number(preferred.has(b.item.category?.id)) - Number(preferred.has(a.item.category?.id)))
      || (a.index - b.index))
    .map(({ item }) => item);
}
