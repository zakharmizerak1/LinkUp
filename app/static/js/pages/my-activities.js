// Мої плани: ті, що я веду, і ті, куди подав(-ла) заявку.
import { h, mount } from '../core/dom.js';
import { navigate } from '../core/router.js';
import { requestStatus } from '../core/format.js';
import { api } from '../api.js';
import { activityCard, activityHref } from '../components/activity-card.js';
import { loading, doneLoading, emptyState, errorState } from '../components/states.js';
import { createButton } from '../components/activity-form.js';
import { requireUser } from './gate.js';

function section(id, title, cards, empty) {
  return h('section', { class: 'stack', 'aria-labelledby': id },
    h('h2', { id, class: 'h3' }, title),
    cards.length ? h('div', { class: 'card-grid' }, cards) : emptyState({ ...empty, headingLevel: 'h3' }));
}

/** Картка плану з позначкою статусу моєї заявки. */
function joinedCard(activity) {
  const card = activityCard(activity);
  const status = requestStatus(activity.my_role);
  if (status) card.append(h('p', { class: `badge badge-${status.tone}` }, status.label));
  return card;
}

export const myActivitiesPage = {
  title: 'Мої плани',
  render(container) {
    if (!requireUser(container, 'Мої плани')) return;
    const body = h('div', { class: 'stack' });
    const openSaved = (saved) => navigate(activityHref(saved.id));
    container.append(h('section', { class: 'page container', 'aria-labelledby': 'mine-title' },
      h('div', { class: 'page-head' }, h('h1', { id: 'mine-title' }, 'Мої плани'), createButton(openSaved)),
      body));
    const load = async () => {
      loading(body, 'Завантажуємо твої плани', 3);
      try {
        const { hosting, joined } = await api('/my/activities');
        doneLoading(body);
        mount(body,
          section('hosting-title', 'Я організовую', hosting.map((a) => activityCard(a)),
            { iconName: 'calendar', title: 'Ти ще не створив(-ла) жодного плану', action: createButton(openSaved) }),
          section('joined-title', 'Мої заявки', joined.map(joinedCard),
            { iconName: 'search', title: 'Заявок поки немає', action: h('a', { class: 'btn btn-secondary', href: '/explore' }, 'Знайти план') }));
      } catch (error) {
        doneLoading(body);
        mount(body, errorState(error, load));
      }
    };
    load();
  },
};
