// Картка активності у вигляді рядка табло «Відправлення»: час, лінія району, назва, вільні місця.
// Точного місця й імен учасників у картці немає: їх бачать лише учасники на сторінці активності.
import { h } from '../core/dom.js';
import { getState } from '../core/store.js';
import { count, formatTime, formatDate } from '../core/format.js';
import { districtInfo, districtLine } from './district-line.js';

export const activityHref = (id) => `/activities/${encodeURIComponent(id)}`;

export const categoryName = (id) => getState().categories.find((c) => c.id === id)?.name || 'План';

export function spotsLabel(activity) {
  if (activity.status !== 'open') return null;
  return activity.free_places > 0
    ? count(activity.free_places, ['вільне місце', 'вільні місця', 'вільних місць'])
    : 'Місць немає';
}

export function activityCard(activity, { headingLevel = 'h3' } = {}) {
  const spots = spotsLabel(activity);
  const district = districtInfo(activity.district_id);
  return h('article', { class: `card activity-card${activity.free_places <= 0 ? ' is-full' : ''}` },
    h('p', { class: 'dep-when' },
      h('time', { class: 'dep-time', datetime: activity.starts_at }, formatTime(activity.starts_at)),
      h('span', { class: 'dep-date' }, h('span', { class: 'visually-hidden' }, 'Коли: '), formatDate(activity.starts_at))),
    districtLine(activity.district_id) || h('span', { class: 'line line-none', 'aria-hidden': 'true' }),
    h('div', { class: 'dep-body' },
      h(headingLevel, {}, h('a', { href: activityHref(activity.id) }, activity.title)),
      h('p', { class: 'activity-card-meta' },
        h('span', {}, h('span', { class: 'visually-hidden' }, 'Категорія: '), categoryName(activity.category_id)),
        district ? h('span', {}, h('span', { class: 'visually-hidden' }, 'Район: '), district.name) : null,
        h('span', {}, h('span', { class: 'visually-hidden' }, 'Організатор: '), `веде ${activity.host.name}`))),
    spots ? h('p', { class: 'dep-seats' }, spots) : null);
}
