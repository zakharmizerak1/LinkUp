// Історія пошуку (FR-022): розкривна панель над результатами. Вимкнена за замовчуванням; вмикає сам користувач.
// Сервер зберігає лише критерії з білого списку (без координат) і не більше 20 записів кожного виду.
import { h, icon } from '../core/dom.js';
import { history as historyApi } from '../api/endpoints.js';
import { getState } from '../core/store.js';
import { formatShortDate } from '../core/format.js';
import { toast, toastError } from './toast.js';

const nameOf = (list, id) => (Array.isArray(list) ? list.find((x) => x.id === Number(id))?.name : null);

/** Короткий опис критеріїв для людини (без технічних ключів). */
export function describeCriteria(kind, params = {}, lookups = getState()) {
  const parts = [];
  if (params.q) parts.push(`«${params.q}»`);
  if (kind === 'activities') {
    if (params.city) parts.push(params.city);
    const category = nameOf(lookups.categories, params.category_id);
    if (category) parts.push(category);
    if (params.from || params.to) parts.push(`${params.from || '…'} — ${params.to || '…'}`);
    if (params.spots) parts.push('є місця');
    if (params.sort === 'budget') parts.push('спершу дешевші');
    if (params.radius_km) parts.push(`у радіусі ${params.radius_km} км`);
    if (params.max_budget) parts.push(`до ${params.max_budget} грн`);
    if (params.district_id) parts.push('район');
  } else {
    if (params.age_min || params.age_max) parts.push(`вік ${params.age_min ?? '…'}–${params.age_max ?? '…'}`);
    const interests = (params.interest_ids || []).map((id) => nameOf(lookups.interests, id)).filter(Boolean);
    if (interests.length) parts.push(interests.slice(0, 3).join(', ') + (interests.length > 3 ? '…' : ''));
    if (params.min_match) parts.push(`збіг від ${params.min_match}%`);
    if (params.group_size) parts.push(`група ${params.group_size}`);
    if (params.at_time) parts.push(`о ${params.at_time}`);
    if (params.budget) parts.push(`до ${params.budget} грн`);
    const rest = ['district_id', 'goal_ids', 'category_ids', 'activity_format'].filter((k) => params[k] != null && params[k] !== '').length;
    if (rest) parts.push(`+${rest} фільтр.`);
  }
  return parts.join(' · ') || 'Усі результати';
}

/**
 * @param {{ kind: 'people'|'activities', onApply: (params: object) => void, lookups?: object }} options
 * @returns {HTMLElement & { record: (params: object) => void }}
 */
export function searchHistoryPanel({ kind, onApply, lookups }) {
  let state = { enabled: false, items: [] };
  let loaded = false;
  const label = h('span', {}, 'Історія пошуку');
  const body = h('div', { class: 'stack history-body' });
  const panel = h('details', { class: 'filters-more history-panel' }, h('summary', {}, icon('history', 'icon icon-sm'), label), body);

  const setEnabled = async (enabled, button) => {
    button.disabled = true;
    try {
      await historyApi.settings(enabled);
      state = enabled ? { enabled, items: [] } : { enabled: false, items: [] };
      draw();
      toast(enabled ? 'Історію пошуку ввімкнено' : 'Історію вимкнено й очищено');
    } catch (error) { toastError(error.message); } finally { button.disabled = false; }
  };

  function draw() {
    label.textContent = state.enabled && state.items.length ? `Історія пошуку (${state.items.length})` : 'Історія пошуку';
    if (!state.enabled) {
      const on = h('button', { type: 'button', class: 'btn btn-secondary btn-sm' }, 'Увімкнути історію');
      on.addEventListener('click', () => setEnabled(true, on));
      body.replaceChildren(
        h('p', { class: 'muted small' }, 'Історія вимкнена. Якщо ввімкнеш, ми збережемо до 20 останніх пошуків лише для тебе: критерії без точних координат і адрес.'),
        h('div', {}, on));
      return;
    }
    const off = h('button', { type: 'button', class: 'btn btn-ghost btn-sm' }, 'Вимкнути й очистити');
    off.addEventListener('click', () => setEnabled(false, off));
    const clear = h('button', { type: 'button', class: 'btn btn-ghost btn-sm', disabled: !state.items.length }, icon('trash-2', 'icon icon-sm'), 'Очистити');
    clear.addEventListener('click', async () => {
      try { await historyApi.clear(kind); state.items = []; draw(); toast('Історію очищено'); } catch (error) { toastError(error.message); }
    });
    const list = h('ul', { class: 'history-list', role: 'list' }, state.items.map((item) => {
      const text = describeCriteria(kind, item.params, lookups || getState());
      return h('li', { class: 'history-item' },
        h('button', { type: 'button', class: 'history-apply', on: { click: () => onApply(item.params) } },
          h('span', { class: 'history-text' }, text), h('span', { class: 'muted small' }, formatShortDate(item.created_at))),
        h('button', { type: 'button', class: 'btn btn-icon btn-ghost btn-sm', 'aria-label': `Видалити з історії: ${text}`, on: { click: async () => {
          try { await historyApi.remove(item.id); state.items = state.items.filter((x) => x.id !== item.id); draw(); } catch (error) { toastError(error.message); }
        } } }, icon('x', 'icon icon-sm')));
    }));
    body.replaceChildren(
      state.items.length ? list : h('p', { class: 'muted small' }, 'Тут з’являться твої пошуки. Натисни на запис, щоб повторити його.'),
      h('div', { class: 'row-wrap' }, clear, off));
  }

  const load = () => historyApi.list(kind).then((data) => { state = { enabled: Boolean(data.enabled), items: data.items || [] }; loaded = true; draw(); })
    .catch(() => { body.replaceChildren(h('p', { class: 'muted small' }, 'Історія тимчасово недоступна.')); });

  /** Записує пошук, якщо історію ввімкнено (сервер усе одно перевіряє згоду й чистить критерії). */
  panel.record = (params) => {
    if (!loaded || !state.enabled) return;
    const clean = Object.fromEntries(Object.entries(params || {}).filter(([, v]) => v !== '' && v != null && !(Array.isArray(v) && !v.length)));
    if (!Object.keys(clean).length) return;
    historyApi.record(kind, clean).then((item) => {
      if (!item) return;
      state.items = [item, ...state.items.filter((x) => x.id !== item.id)].slice(0, 20);
      draw();
    }).catch(() => { /* історія не заважає пошуку */ });
  };
  draw();
  if (getState().me) load();
  return panel;
}
