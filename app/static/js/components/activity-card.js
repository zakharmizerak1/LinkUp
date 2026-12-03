// Картка плану. Уся картка — одне посилання на деталі (/activities/ID).
// Приватність (SEC-004): у картці немає імен учасників і точного місця — лише місто, категорія, час і кількість.
import { h } from '../core/dom.js';
import { count, formatTime, formatDate } from '../core/format.js';
import { districtInfo, districtLine } from './district-line.js';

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

/** Рядок табло «Відправлення»: час — головна цифра, район — лінія маршруту, місця — праворуч. */
export function activityCard(activity, { headingLevel = 'h3' } = {}) {
  const spots = spotsLabel(activity);
  const full = activity.spots_left <= 0;
  const district = districtInfo(activity.district_id);
  const where = [district?.name, activity.city].filter(Boolean).join(' · ');
  return h('article', { class: `card activity-card${full ? ' is-full' : ''}` },
    h('p', { class: 'dep-when' },
      h('time', { class: 'dep-time', datetime: activity.starts_at || null }, formatTime(activity.starts_at)),
      h('span', { class: 'dep-date' }, h('span', { class: 'visually-hidden' }, 'Коли: '), formatDate(activity.starts_at))),
    districtLine(activity.district_id) || h('span', { class: 'line line-none', 'aria-hidden': 'true' }),
    h('div', { class: 'dep-body' },
      h(headingLevel, {}, h('a', { href: activityHref(activity.id) }, activity.title)),
      h('p', { class: 'activity-card-meta' },
        h('span', {}, h('span', { class: 'visually-hidden' }, 'Категорія: '), activity.category?.name || 'План'),
        where ? h('span', {}, h('span', { class: 'visually-hidden' }, 'Де: '), where) : null,
        activity.host?.name ? h('span', {}, h('span', { class: 'visually-hidden' }, 'Організатор: '), `веде ${activity.host.name}`) : null),
      activity.description ? h('p', { class: 'desc' }, activity.description) : null),
    spots ? h('p', { class: 'dep-seats' }, spots) : null);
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
