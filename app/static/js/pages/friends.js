// «Друзі» (/friends): друзі, вхідні й надіслані запити, заблоковані. Доступна вкладка tablist.
// Списки — заплановані GET /api/friendships ({user_id,status,outgoing}) і GET /api/me/blocks ({user_id,created_at}).
// Імена підтягуються з GET /api/users/{id}; недоступний профіль показується без імені, а не вигадується.
import { h, icon, mount } from '../core/dom.js';
import { getState } from '../core/store.js';
import { friendships as friendshipsApi, blocks as blocksApi, users as usersApi } from '../api/endpoints.js';
import { readPage, pageParams } from '../api/pagination.js';
import { loadMore } from '../components/load-more.js';
import { loading, doneLoading, emptyState, errorState, unavailableState } from '../components/states.js';
import { relationActions } from '../components/social-actions.js';
import { splitFriendships } from '../core/social-model.js';
import { initials, formatShortDate } from '../core/format.js';
import { signInGate } from './gate.js';

const TABS = [
  { id: 'friends', label: 'Друзі', empty: ['users', 'Друзів поки немає', 'Знайди людей зі спільними інтересами й надішли запит.'] },
  { id: 'incoming', label: 'Запити', empty: ['inbox', 'Нових запитів немає', 'Тут зʼявляться люди, які хочуть додати тебе в друзі.'] },
  { id: 'outgoing', label: 'Надіслані', empty: ['send', 'Ти ще нікому не надсилав(-ла) запит', 'Запити, які чекають відповіді, будуть тут.'] },
  { id: 'blocked', label: 'Заблоковані', empty: ['ban', 'Нікого не заблоковано', 'Заблоковані люди не бачать тебе, а ти — їх.'] },
];

/** Імена для списку ID; профіль, який не можна прочитати, лишається без імені. */
async function withNames(items) {
  const people = await Promise.all(items.map((item) => usersApi.get(item.user_id).catch(() => null)));
  return items.map((item, i) => ({ ...item, name: people[i]?.name || null }));
}

export const friendsPage = {
  title: 'Друзі',
  render(container) {
    if (!getState().me) { signInGate(container, 'Друзі', 'Увійди, щоб бачити друзів і запити.'); return; }
    const panel = h('div', { class: 'tab-panel', role: 'tabpanel', id: 'friends-panel', tabindex: '0' });
    const buttons = TABS.map((t, i) => h('button', { type: 'button', class: 'tab', role: 'tab', id: `tab-${t.id}`, 'aria-controls': 'friends-panel', 'aria-selected': String(i === 0), tabindex: i === 0 ? '0' : '-1' }, t.label));
    const tablist = h('div', { class: 'tabs', role: 'tablist', 'aria-label': 'Розділи друзів' }, buttons);
    container.append(h('section', { class: 'page container', 'aria-labelledby': 'friends-title' },
      h('div', { class: 'page-head' }, h('div', {}, h('h1', { id: 'friends-title' }, 'Друзі')),
        h('a', { class: 'btn btn-primary', href: '/people' }, icon('user-plus', 'icon icon-sm'), 'Знайти людей')),
      tablist, panel));

    // Спільний стан для relationActions: після дії рядок перемальовується, а список вкладки оновлюється при перемиканні.
    const relations = { friendships: [], blocks: [], available: true };
    let active = 0;

    const row = (item, onChange) => {
      const slot = h('div', {});
      const name = item.name || 'Користувач недоступний';
      const draw = () => mount(slot, relationActions({ userId: item.user_id, name, relations, compact: true, onChange: () => { draw(); onChange?.(); } }));
      draw();
      return h('li', { class: 'card person-row' },
        h('span', { class: 'avatar', 'aria-hidden': 'true' }, initials(item.name || '?')),
        h('div', { class: 'stack-xs person-row-main' },
          item.name ? h('a', { href: `/people?user=${item.user_id}` }, item.name) : h('span', { class: 'muted' }, name),
          item.created_at ? h('span', { class: 'muted small' }, `з ${formatShortDate(item.created_at)}`) : null),
        slot);
    };

    const load = async () => {
      const tab = TABS[active];
      loading(panel, 'Завантажуємо', 3);
      try {
        const fetchPage = async (offset) => {
          const params = pageParams(null, offset, tab.id === 'blocked' ? 20 : 50);
          if (tab.id === 'blocked') {
            const page = readPage(await blocksApi.list(params));
            relations.blocks.push(...page.items.filter((b) => !relations.blocks.some((x) => x.user_id === b.user_id)));
            return { items: await withNames(page.items), next_offset: page.next };
          }
          const page = readPage(await friendshipsApi.list(params));
          for (const f of page.items) if (!relations.friendships.some((x) => x.user_id === f.user_id)) relations.friendships.push(f);
          return { items: await withNames(splitFriendships(page.items)[tab.id]), next_offset: page.next };
        };
        const first = readPage(await fetchPage(0));
        doneLoading(panel);
        const list = h('ul', { class: 'person-list', role: 'list' }, first.items.map((item) => row(item)));
        const more = loadMore({ fetchPage, append: (items) => list.append(...items.map((item) => row(item))) });
        more.setNext(first.next);
        const [iconName, title, text] = tab.empty;
        mount(panel, first.items.length || first.next !== null
          ? h('div', { class: 'stack' }, list, more.node)
          : emptyState({ iconName, title, text, action: tab.id === 'friends' ? h('a', { class: 'btn btn-secondary', href: '/people' }, 'До людей') : null, headingLevel: 'h2' }));
      } catch (error) {
        doneLoading(panel);
        mount(panel, error?.kind === 'unavailable'
          ? unavailableState({ title: 'Друзі скоро зʼявляться', text: 'Запити в друзі й блокування ще підключаються на сервері. Інтерфейс уже готовий.' })
          : errorState(error, load));
      }
    };

    const select = (index, focus = true) => {
      active = index;
      buttons.forEach((b, i) => { b.setAttribute('aria-selected', String(i === index)); b.tabIndex = i === index ? 0 : -1; });
      panel.setAttribute('aria-labelledby', buttons[index].id);
      if (focus) buttons[index].focus();
      load();
    };
    buttons.forEach((b, i) => b.addEventListener('click', () => select(i, false)));
    tablist.addEventListener('keydown', (e) => {
      const i = buttons.indexOf(document.activeElement);
      if (i < 0) return;
      if (e.key === 'ArrowRight') { e.preventDefault(); select((i + 1) % TABS.length); }
      if (e.key === 'ArrowLeft') { e.preventDefault(); select((i - 1 + TABS.length) % TABS.length); }
    });
    select(0, false);
  },
};
