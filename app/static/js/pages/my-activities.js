// «Мої плани»: вкладки «Організовую», «Мої заявки» та «Обране» (доступний патерн tablist).
import { h, icon, mount } from '../core/dom.js';
import { getState } from '../core/store.js';
import { my, activities as activitiesApi, favorites as favoritesApi } from '../api/endpoints.js';
import { isAborted } from '../api/client.js';
import { activityCard, activityHref } from '../components/activity-card.js';
import { openActivityForm, createPlanButton } from '../components/activity-form.js';
import { confirmDialog } from '../components/dialog.js';
import { toast, toastError } from '../components/toast.js';
import { loading, doneLoading, emptyState, errorState } from '../components/states.js';
import { count, requestStatus, formatDate, formatTime, parseApiDate } from '../core/format.js';
import { navigate } from '../core/router.js';
import { signInGate } from './gate.js';
import { loadMore } from '../components/load-more.js';
import { pageParams, readPage } from '../api/pagination.js';

const tone = (t) => (t === 'neutral' ? '' : ` badge-${t}`);

export const myActivitiesPage = {
  title: 'Мої плани',
  render(container) {
    if (!getState().me) { signInGate(container, 'Мої плани', 'Увійди, щоб бачити свої плани й заявки.'); return undefined; }
    const tabs = [
      { id: 'hosting', label: 'Організовую' },
      { id: 'requests', label: 'Мої заявки' },
      { id: 'favorites', label: 'Обране' },
    ];
    const panel = h('div', { class: 'tab-panel', role: 'tabpanel', tabindex: '0' });
    const tabButtons = tabs.map((t, i) => h('button', { type: 'button', class: 'tab', role: 'tab', id: `tab-${t.id}`, 'aria-controls': 'my-panel', 'aria-selected': i === 0 ? 'true' : 'false', tabindex: i === 0 ? '0' : '-1' }, t.label));
    panel.id = 'my-panel';
    const tablist = h('div', { class: 'tabs', role: 'tablist', 'aria-label': 'Розділи моїх планів' }, tabButtons);

    container.append(h('section', { class: 'page container', 'aria-labelledby': 'my-title' },
      h('div', { class: 'page-head' },
        h('div', {}, h('h1', { id: 'my-title' }, 'Мої плани')),
        createPlanButton((a) => navigate(activityHref(a.id)))),
      tablist, panel));

    let data = null;
    const showHosting = () => {
      const hosted = data.hosted;
      if (!hosted.length) {
        mount(panel, emptyState({ iconName: 'calendar', title: 'Ти ще нічого не організовуєш', text: 'Запропонуй план, і компанія знайдеться.', action: createPlanButton((a) => navigate(activityHref(a.id))), headingLevel: 'h2' }));
        return;
      }
      const hostedCard = (a) => {
        const pending = (a.requests || []).filter((r) => r.status === 'pending').length;
        const open = (a.status ?? 'open') === 'open' && (parseApiDate(a.starts_at)?.getTime() ?? 0) > Date.now();
        const remove = h('button', { type: 'button', class: 'btn btn-ghost btn-sm' }, icon('trash-2', 'icon icon-sm'), 'Скасувати');
        remove.addEventListener('click', async () => {
          const ok = await confirmDialog({ title: 'Скасувати план?', message: `«${a.title}» зникне з каталогу. Цю дію не можна скасувати.`, confirmLabel: 'Скасувати план', danger: true });
          if (!ok) return;
          try { await activitiesApi.remove(a.id); toast('План скасовано'); load(); } catch (error) { toastError(error.message); }
        });
        return h('div', { class: 'owned' },
          activityCard(a, { headingLevel: 'h2' }),
          h('div', { class: 'owned-bar' },
            pending ? h('a', { class: 'badge badge-warning', href: activityHref(a.id) }, icon('bell', 'icon icon-sm'), count(pending, ['нова заявка', 'нові заявки', 'нових заявок'])) : h('span', { class: 'muted small' }, 'Нових заявок немає'),
            open ? h('div', { class: 'owned-actions' },
              h('button', { type: 'button', class: 'btn btn-ghost btn-sm', on: { click: () => openActivityForm({ activity: a, onSaved: load }) } }, icon('pencil', 'icon icon-sm'), 'Редагувати'),
              remove) : null));
      };
      const grid = h('div', { class: 'card-grid' }, hosted.map(hostedCard));
      // Курсор живе в data, тож перемикання вкладок не губить уже завантажені сторінки.
      const more = loadMore({
        fetchPage: (offset) => my.activities(pageParams(null, offset)),
        append(list) { data.hosted.push(...list); grid.append(...list.map(hostedCard)); },
        onNext(next) { data.hostedNext = next; },
      });
      more.setNext(data.hostedNext);
      mount(panel, h('div', { class: 'stack' }, grid, more.node));
    };
    const showRequests = () => {
      const list = data.requests;
      if (!list.length) {
        mount(panel, emptyState({ iconName: 'inbox', title: 'Заявок ще немає', text: 'Знайди план, який тобі до душі, і подай заявку.', action: h('a', { class: 'btn btn-primary', href: '/explore' }, 'Знайти план'), headingLevel: 'h2' }));
        return;
      }
      const requestCard = (r) => {
        const st = requestStatus(r.status);
        return h('li', { class: 'card request-card' },
          h('div', { class: 'stack' },
            h('span', { class: `badge${tone(st.tone)}` }, st.label),
            h('h2', { class: 'h3' }, h('a', { href: activityHref(r.activity.id) }, r.activity.title)),
            h('p', { class: 'muted small' }, `${formatDate(r.activity.starts_at)}, ${formatTime(r.activity.starts_at)} · ${r.activity.city} · організатор ${r.activity.host?.name || ''}`)),
          r.status === 'accepted' ? h('a', { class: 'btn btn-secondary btn-sm', href: `/chats?activity_id=${r.activity.id}` }, icon('message-circle', 'icon icon-sm'), 'Чат') : null);
      };
      const ul = h('ul', { class: 'request-cards', role: 'list' }, list.map(requestCard));
      const more = loadMore({
        fetchPage: (offset) => my.requests(pageParams(null, offset)),
        append(items) { data.requests.push(...items); ul.append(...items.map(requestCard)); },
        onNext(next) { data.requestsNext = next; },
      });
      more.setNext(data.requestsNext);
      mount(panel, h('div', { class: 'stack' }, ul, more.node));
    };
    let active = 'hosting';
    // Обране — запланований GET /api/me/favorites (Page<{id,title,starts_at}>), вантажиться при відкритті вкладки.
    const showFavorites = async () => {
      loading(panel, 'Завантажуємо обране', 2);
      const fetchPage = (offset) => favoritesApi.list(pageParams(null, offset));
      const item = (f) => {
        const remove = h('button', { type: 'button', class: 'btn btn-ghost btn-sm' }, icon('x', 'icon icon-sm'), 'Прибрати', h('span', { class: 'visually-hidden' }, `: ${f.title}`));
        const li = h('li', { class: 'card request-card' },
          h('div', { class: 'stack' }, h('h2', { class: 'h3' }, h('a', { href: activityHref(f.id) }, f.title)),
            h('p', { class: 'muted small' }, `${formatDate(f.starts_at)}, ${formatTime(f.starts_at)}`)), remove);
        remove.addEventListener('click', async () => {
          remove.disabled = true;
          try { await favoritesApi.remove(f.id); li.remove(); toast('Прибрано з обраного'); } catch (error) { remove.disabled = false; toastError(error.message); }
        });
        return li;
      };
      try {
        const first = readPage(await fetchPage(0));
        if (active !== 'favorites') return;
        doneLoading(panel);
        const ul = h('ul', { class: 'request-cards', role: 'list' }, first.items.map(item));
        const more = loadMore({ fetchPage, append: (items) => ul.append(...items.map(item)) });
        more.setNext(first.next);
        mount(panel, first.items.length ? h('div', { class: 'stack' }, ul, more.node)
          : emptyState({ iconName: 'heart', title: 'В обраному порожньо', text: 'Тисни «В обране» на сторінці плану, щоб не загубити цікаве.', action: h('a', { class: 'btn btn-primary', href: '/explore' }, 'До планів'), headingLevel: 'h2' }));
      } catch (error) {
        if (isAborted(error) || active !== 'favorites') return;
        doneLoading(panel);
        mount(panel, errorState(error, showFavorites));
      }
    };
    const show = () => (active === 'hosting' ? showHosting() : active === 'requests' ? showRequests() : showFavorites());
    const select = (index, focus = true) => {
      tabButtons.forEach((b, i) => { b.setAttribute('aria-selected', String(i === index)); b.tabIndex = i === index ? 0 : -1; });
      panel.setAttribute('aria-labelledby', tabButtons[index].id);
      active = tabs[index].id;
      if (focus) tabButtons[index].focus();
      if (data || active === 'favorites') show();
    };
    tabButtons.forEach((b, i) => b.addEventListener('click', () => select(i, false)));
    tablist.addEventListener('keydown', (e) => {
      const i = tabButtons.indexOf(document.activeElement);
      if (i < 0) return;
      if (e.key === 'ArrowRight') { e.preventDefault(); select((i + 1) % tabs.length); }
      if (e.key === 'ArrowLeft') { e.preventDefault(); select((i - 1 + tabs.length) % tabs.length); }
    });
    panel.setAttribute('aria-labelledby', tabButtons[0].id);

    const pendingIn = (list) => list.reduce((sum, a) => sum + (a.requests || []).filter((r) => r.status === 'pending').length, 0);
    const countPendingFrom = async (offset) => {
      let total = 0;
      let next = offset;
      for (let guard = 0; next !== null && guard < 40; guard += 1) {
        const page = readPage(await my.activities(pageParams(null, next, 50)));
        total += pendingIn(page.items);
        next = page.next;
      }
      return total;
    };
    const load = async () => {
      loading(panel, 'Завантажуємо твої плани', 3);
      try {
        // Серверна пагінація: перша сторінка кожної вкладки, далі — «Показати ще».
        const [hostedPage, requestsPage] = (await Promise.all([my.activities(pageParams(null, 0)), my.requests(pageParams(null, 0))])).map(readPage);
        doneLoading(panel);
        const hosted = hostedPage.items;
        data = { hosted, hostedNext: hostedPage.next, requests: requestsPage.items, requestsNext: requestsPage.next };
        const setBadge = (n) => tabButtons[0].replaceChildren('Організовую', n ? h('span', { class: 'badge badge-warning tab-count' }, String(n), h('span', { class: 'visually-hidden' }, ' нових заявок')) : '');
        setBadge(pendingIn(hosted));
        show();
        // Лічильник охоплює всі плани, а не лише першу сторінку: решту дочитуємо у фоні сторінками по 50.
        if (hostedPage.next !== null) {
          countPendingFrom(hostedPage.next).then((extra) => setBadge(pendingIn(hosted.slice(0, hostedPage.items.length)) + extra)).catch(() => {});
        }
      } catch (error) {
        if (isAborted(error)) return;
        doneLoading(panel);
        mount(panel, errorState(error, load));
      }
    };
    load();
    const onSaved = () => load();
    window.addEventListener('linkup:activity-saved', onSaved);
    return () => window.removeEventListener('linkup:activity-saved', onSaved);
  },
};
