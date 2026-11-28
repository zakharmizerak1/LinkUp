// «Мої плани»: вкладки «Організовую» та «Мої заявки» (доступний патерн tablist).
import { h, icon, mount } from '../core/dom.js';
import { getState } from '../core/store.js';
import { my, activities as activitiesApi } from '../api/endpoints.js';
import { isAborted } from '../api/client.js';
import { activityCard, activityHref } from '../components/activity-card.js';
import { openActivityForm, createPlanButton } from '../components/activity-form.js';
import { confirmDialog } from '../components/dialog.js';
import { toast, toastError } from '../components/toast.js';
import { loading, doneLoading, emptyState, errorState } from '../components/states.js';
import { count, requestStatus, formatDate, formatTime, parseApiDate } from '../core/format.js';
import { navigate } from '../core/router.js';
import { signInGate } from './gate.js';

const tone = (t) => (t === 'neutral' ? '' : ` badge-${t}`);

export const myActivitiesPage = {
  title: 'Мої плани',
  render(container) {
    if (!getState().me) { signInGate(container, 'Мої плани', 'Увійди, щоб бачити свої плани й заявки.'); return undefined; }
    const tabs = [
      { id: 'hosting', label: 'Організовую' },
      { id: 'requests', label: 'Мої заявки' },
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
      mount(panel, h('div', { class: 'card-grid' }, hosted.map((a) => {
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
      })));
    };
    const showRequests = () => {
      const list = data.requests;
      if (!list.length) {
        mount(panel, emptyState({ iconName: 'inbox', title: 'Заявок ще немає', text: 'Знайди план, який тобі до душі, і подай заявку.', action: h('a', { class: 'btn btn-primary', href: '/explore' }, 'Знайти план'), headingLevel: 'h2' }));
        return;
      }
      mount(panel, h('ul', { class: 'request-cards', role: 'list' }, list.map((r) => {
        const st = requestStatus(r.status);
        return h('li', { class: 'card request-card' },
          h('div', { class: 'stack' },
            h('span', { class: `badge${tone(st.tone)}` }, st.label),
            h('h2', { class: 'h3' }, h('a', { href: activityHref(r.activity.id) }, r.activity.title)),
            h('p', { class: 'muted small' }, `${formatDate(r.activity.starts_at)}, ${formatTime(r.activity.starts_at)} · ${r.activity.city} · організатор ${r.activity.host?.name || ''}`)),
          r.status === 'accepted' ? h('a', { class: 'btn btn-secondary btn-sm', href: `/chats?activity_id=${r.activity.id}` }, icon('message-circle', 'icon icon-sm'), 'Чат') : null);
      })));
    };
    let active = 'hosting';
    const show = () => (active === 'hosting' ? showHosting() : showRequests());
    const select = (index, focus = true) => {
      tabButtons.forEach((b, i) => { b.setAttribute('aria-selected', String(i === index)); b.tabIndex = i === index ? 0 : -1; });
      panel.setAttribute('aria-labelledby', tabButtons[index].id);
      active = tabs[index].id;
      if (focus) tabButtons[index].focus();
      if (data) show();
    };
    tabButtons.forEach((b, i) => b.addEventListener('click', () => select(i, false)));
    tablist.addEventListener('keydown', (e) => {
      const i = tabButtons.indexOf(document.activeElement);
      if (i < 0) return;
      if (e.key === 'ArrowRight') { e.preventDefault(); select((i + 1) % tabs.length); }
      if (e.key === 'ArrowLeft') { e.preventDefault(); select((i - 1 + tabs.length) % tabs.length); }
    });
    panel.setAttribute('aria-labelledby', tabButtons[0].id);

    const load = async () => {
      loading(panel, 'Завантажуємо твої плани', 3);
      try {
        const [hosted, requests] = await Promise.all([my.activities(), my.requests()]);
        doneLoading(panel);
        data = { hosted, requests };
        const pendingTotal = hosted.reduce((s, a) => s + (a.requests || []).filter((r) => r.status === 'pending').length, 0);
        tabButtons[0].replaceChildren('Організовую', pendingTotal ? h('span', { class: 'badge badge-warning tab-count' }, String(pendingTotal), h('span', { class: 'visually-hidden' }, ' нових заявок')) : '');
        show();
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
