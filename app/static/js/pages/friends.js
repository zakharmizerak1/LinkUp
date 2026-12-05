// Друзі: прийняті друзі, вхідні та вихідні запити.
import { h, mount } from '../core/dom.js';
import { api } from '../api.js';
import { avatar } from '../components/avatar.js';
import { districtInfo } from '../components/district-line.js';
import { loading, doneLoading, emptyState, errorState } from '../components/states.js';
import { toastError } from '../components/toast.js';
import { requireUser } from './gate.js';

function personRow(person, actions) {
  const meta = [`${person.age} р.`, districtInfo(person.district_id)?.name].filter(Boolean).join(' · ');
  return h('li', { class: 'card person-row' }, avatar(person, 'sm'),
    h('div', { class: 'stack-xs person-row-main' },
      h('a', { href: `/people/${person.id}` }, h('strong', {}, person.name)),
      h('span', { class: 'muted small' }, meta)),
    h('div', { class: 'action-row' }, actions));
}

export const friendsPage = {
  title: 'Друзі',
  render(container) {
    if (!requireUser(container, 'Друзі')) return;
    const body = h('div', { class: 'stack' });
    container.append(h('section', { class: 'page container', 'aria-labelledby': 'friends-title' },
      h('div', { class: 'page-head' }, h('div', {}, h('h1', { id: 'friends-title' }, 'Друзі'),
        h('p', {}, 'Писати повідомлення можна лише друзям.'))),
      body));

    const load = async () => {
      loading(body, 'Завантажуємо друзів', 2);
      try {
        const { friends, incoming, outgoing } = await api('/friends');
        doneLoading(body);
        const button = (label, className, method, path) => {
          const el = h('button', { type: 'button', class: className }, label);
          el.addEventListener('click', async () => {
            el.disabled = true;
            try { await api(path, { method }); load(); } catch (error) { toastError(error.message); el.disabled = false; }
          });
          return el;
        };
        const group = (id, title, people, actions) => (people.length
          ? h('section', { class: 'stack', 'aria-labelledby': id }, h('h2', { id, class: 'h3' }, `${title} · ${people.length}`),
            h('ul', { class: 'person-list', role: 'list' }, people.map((p) => personRow(p, actions(p)))))
          : null);
        mount(body,
          group('incoming-title', 'Запити до тебе', incoming, (p) => [
            button('Прийняти', 'btn btn-primary btn-sm', 'POST', `/friends/${p.id}/accept`),
            button('Відхилити', 'btn btn-secondary btn-sm', 'DELETE', `/friends/${p.id}`)]),
          friends.length
            ? group('list-title', 'Мої друзі', friends, (p) => [h('a', { class: 'btn btn-secondary btn-sm', href: `/messages/${p.id}` }, 'Написати')])
            : emptyState({ iconName: 'users', title: 'Друзів поки немає', text: 'Знайди людей зі спільними інтересами.', action: h('a', { class: 'btn btn-primary', href: '/people' }, 'Знайти людей') }),
          group('outgoing-title', 'Мої запити', outgoing, (p) => [button('Скасувати', 'btn btn-ghost btn-sm', 'DELETE', `/friends/${p.id}`)]));
      } catch (error) {
        doneLoading(body);
        mount(body, errorState(error, load));
      }
    };
    load();
  },
};
