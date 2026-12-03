// Інтерактивна карта на Leaflet із налаштовуваною підкладкою (FR-029).
//
// Приватність і сторонні запити
//  * Leaflet лежить у /static/vendor (script-src 'self'); єдиний сторонній запит — зображення тайлів.
//  * Тайли завантажуються лише після явної дії (кнопка «Карта», «Обрати на карті»): постачальник бачить
//    IP-адресу та область перегляду. Referer — лише origin (strict-origin-when-cross-origin), без шляху.
//  * Стороннім маркер ставиться в публічний центр району (коло ~700 м), а не в точку зустрічі (H-01).
//    Точну точку бачать організатор і учасники; її карта не наближає далі `private_max_zoom`.
//  * Вміст спливаючих вікон будується DOM-вузлами, а не HTML-рядками (назви планів — дані користувачів).
//  * Без тайлів (вимкнено, офлайн, помилка) лишається схематична карта без зовнішніх запитів.
import { h, icon } from '../core/dom.js';
import { api } from '../api/client.js';
import { lookups } from '../api/endpoints.js';
import { formatDate, formatTime } from '../core/format.js';
import { formatDistance, LVIV_CENTER } from '../core/social-model.js';
import { activityHref } from './activity-card.js';

const BASE = '/static/vendor/leaflet-1.9.4';
let leafletPromise = null;
let configPromise = null;
let districtPromise = null;

export function mapConfig() {
  configPromise ||= api('/map/config').catch(() => ({ tiles: null, private_max_zoom: 16 }));
  return configPromise;
}

function districtCenters() {
  districtPromise ||= lookups.districts().then((list) => new Map((list || [])
    .filter((d) => Number.isFinite(d.center_lat) && Number.isFinite(d.center_lon))
    .map((d) => [d.id, { lat: d.center_lat, lon: d.center_lon, name: d.name }]))).catch(() => new Map());
  return districtPromise;
}

/** Підвантажує Leaflet один раз (стилі + скрипт із власного джерела). */
export function loadLeaflet() {
  if (window.L?.map) return Promise.resolve(window.L);
  leafletPromise ||= new Promise((resolve, reject) => {
    if (!document.querySelector(`link[href="${BASE}/leaflet.css"]`)) {
      document.head.append(h('link', { rel: 'stylesheet', href: `${BASE}/leaflet.css` }));
    }
    const script = h('script', { src: `${BASE}/leaflet.js`, async: true });
    script.addEventListener('load', () => (window.L?.map ? resolve(window.L) : reject(new Error('Leaflet unavailable'))));
    script.addEventListener('error', () => { leafletPromise = null; reject(new Error('Leaflet failed to load')); });
    document.head.append(script);
  });
  return leafletPromise;
}

const escapeHtml = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

function addTiles(L, map, tiles, onBroken) {
  const href = /^https:\/\/[^\s"'<>]+$/.test(tiles.attribution_url || '') ? tiles.attribution_url : null;
  const text = escapeHtml(tiles.attribution || '© OpenStreetMap contributors');
  const attribution = href ? `<a href="${escapeHtml(href)}" target="_blank" rel="noopener noreferrer">${text}</a>` : text;
  let loaded = 0; let failed = 0;
  const layer = L.tileLayer(tiles.url, {
    maxZoom: tiles.max_zoom || 19, attribution, referrerPolicy: 'strict-origin-when-cross-origin', crossOrigin: false,
  });
  layer.on('tileload', () => { loaded += 1; });
  layer.on('tileerror', () => { failed += 1; if (!loaded && failed >= 6) onBroken(); });
  layer.addTo(map);
  map.attributionControl.setPrefix('<a href="https://leafletjs.com" target="_blank" rel="noopener noreferrer">Leaflet</a>');
}

function pinIcon(L, label, { approximate = false, active = false } = {}) {
  return L.divIcon({
    className: `map-pin${approximate ? ' map-pin-approx' : ''}${active ? ' is-active' : ''}`,
    html: `<span>${escapeHtml(label)}</span>`, iconSize: [30, 30], iconAnchor: [15, 15], popupAnchor: [0, -14],
  });
}

function popupNode(list, approximate, districtName) {
  return h('div', { class: 'map-popup-body' },
    approximate ? h('p', { class: 'muted small' }, `Район: ${districtName || 'приблизно'}. Точне місце бачать учасники.`) : null,
    h('ul', { class: 'map-popup-list', role: 'list' }, list.map((a) => h('li', {},
      h('a', { href: activityHref(a.id) }, a.title),
      h('span', { class: 'muted small' }, ` · ${formatDate(a.starts_at)}, ${formatTime(a.starts_at)}`,
        Number.isFinite(a.distance_km) ? ` · ${a.distance_approximate ? '≈ ' : ''}${formatDistance(a.distance_km)}` : '')))));
}

/**
 * Каталог або радіусний пошук: маркери + синхронізований список.
 * @param {{ items: object[], center?: {lat:number,lon:number}|null, radiusKm?: number, title?: string,
 *           fallback: () => Node }} options
 */
export function interactiveMap({ items = [], center = null, radiusKm = 0, title = 'Карта планів', fallback }) {
  const canvas = h('div', { class: 'leaflet-canvas', role: 'region', 'aria-label': `${title}. Використовуй список нижче для навігації з клавіатури.` });
  const notice = h('p', { class: 'muted small' }, 'Завантажуємо карту…');
  const list = h('ol', { class: 'map-list map-sync-list' });
  const root = h('section', { class: 'map stack', 'aria-label': title }, h('div', { class: 'map-frame' }, canvas), notice, list);

  Promise.all([mapConfig(), districtCenters()]).then(async ([config, centers]) => {
    if (!config.tiles) { root.replaceWith(fallback()); return; }
    let L;
    try { L = await loadLeaflet(); } catch { root.replaceWith(fallback()); return; }
    if (!root.isConnected) await new Promise((r) => requestAnimationFrame(r));
    const origin = center || LVIV_CENTER;
    const map = L.map(canvas, { scrollWheelZoom: false, zoomControl: true }).setView([origin.lat, origin.lon], radiusKm ? 13 : 12);
    canvas.addEventListener('focus', () => map.scrollWheelZoom.enable());
    canvas.addEventListener('click', () => map.scrollWheelZoom.enable());
    addTiles(L, map, config.tiles, () => { notice.textContent = 'Підкладка карти зараз недоступна: точки показано на порожньому тлі.'; });

    const groups = new Map(); // ключ: exact:<id> або district:<id>
    for (const a of items) {
      if (Number.isFinite(a.latitude) && Number.isFinite(a.longitude)) groups.set(`exact:${a.id}`, { lat: a.latitude, lon: a.longitude, items: [a], approximate: false });
      else if (centers.has(a.district_id)) {
        const c = centers.get(a.district_id);
        const g = groups.get(`district:${a.district_id}`) || { lat: c.lat, lon: c.lon, items: [], approximate: true, name: c.name };
        g.items.push(a);
        groups.set(`district:${a.district_id}`, g);
      }
    }
    const bounds = [];
    const byActivity = new Map();
    let n = 0;
    for (const g of groups.values()) {
      n += 1;
      const label = g.approximate ? String(g.items.length) : String(n);
      if (g.approximate) L.circle([g.lat, g.lon], { radius: 700, className: 'map-area', interactive: false }).addTo(map);
      const marker = L.marker([g.lat, g.lon], { icon: pinIcon(L, label, { approximate: g.approximate }), keyboard: true,
        title: g.approximate ? `${g.name}: ${g.items.length} план(и)` : g.items[0].title, alt: g.items[0].title });
      marker.bindPopup(popupNode(g.items, g.approximate, g.name), { maxWidth: 280 });
      marker.on('popupopen', () => highlight(g.items.map((a) => a.id)));
      marker.addTo(map);
      bounds.push([g.lat, g.lon]);
      for (const a of g.items) byActivity.set(a.id, { marker, g });
    }
    if (center && radiusKm > 0) {
      L.circle([center.lat, center.lon], { radius: radiusKm * 1000, className: 'map-radius-area', interactive: false }).addTo(map);
      bounds.push([center.lat, center.lon]);
    }
    if (bounds.length > 1) map.fitBounds(bounds, { padding: [32, 32], maxZoom: 15 });
    else if (bounds.length === 1) map.setView(bounds[0], 14);

    function highlight(ids) {
      for (const li of list.children) li.classList.toggle('is-active', ids.includes(Number(li.dataset.id)));
    }
    const shown = items.filter((a) => byActivity.has(a.id));
    list.replaceChildren(...shown.map((a) => {
      const { marker, g } = byActivity.get(a.id);
      const focus = h('button', { type: 'button', class: 'btn btn-ghost btn-sm', 'aria-label': `Показати на карті: ${a.title}` }, icon('map-pin', 'icon icon-sm'));
      focus.addEventListener('click', () => { map.setView(marker.getLatLng(), Math.max(map.getZoom(), g.approximate ? 13 : 15)); marker.openPopup(); });
      return h('li', { dataset: { id: a.id } }, focus, h('a', { href: activityHref(a.id) }, a.title),
        h('span', { class: 'muted small' }, ` · ${formatDate(a.starts_at)}${g.approximate ? ` · район ${g.name}` : ''}`,
          Number.isFinite(a.distance_km) ? ` · ${a.distance_approximate ? '≈ ' : ''}${formatDistance(a.distance_km)}` : ''));
    }));
    const missing = items.length - shown.length;
    notice.textContent = [
      shown.length ? `На карті ${shown.length} з ${items.length}.` : 'Немає планів із місцем на карті.',
      'Сторонні бачать план лише в межах району; точну точку — організатор і учасники.',
      missing ? `Ще ${missing} без району чи точки.` : '',
      'Тайли надає постачальник підкладки: він бачить область перегляду.',
    ].filter(Boolean).join(' ');
    setTimeout(() => map.invalidateSize(), 0);
  });
  return root;
}

/** Одна точка зустрічі для учасників (масштаб обмежено `private_max_zoom`). */
export function meetingPointMap({ activity, fallback }) {
  const canvas = h('div', { class: 'leaflet-canvas leaflet-canvas-small', role: 'region', 'aria-label': 'Точка зустрічі на карті' });
  const root = h('section', { class: 'map stack', 'aria-label': 'Точка зустрічі' }, h('div', { class: 'map-frame' }, canvas),
    h('p', { class: 'muted small' }, 'Точку бачиш лише ти та інші учасники. Підкладку завантажує постачальник карти.'));
  Promise.all([mapConfig(), loadLeaflet()]).then(([config, L]) => {
    if (!config.tiles) { root.replaceWith(fallback()); return; }
    const zoom = Math.min(15, config.private_max_zoom || 16);
    const map = L.map(canvas, { scrollWheelZoom: false, maxZoom: config.private_max_zoom || 16 }).setView([activity.latitude, activity.longitude], zoom);
    addTiles(L, map, { ...config.tiles, max_zoom: config.private_max_zoom || 16 }, () => {});
    L.marker([activity.latitude, activity.longitude], { icon: pinIcon(L, '•'), title: activity.title, keyboard: true }).addTo(map);
    setTimeout(() => map.invalidateSize(), 0);
  }).catch(() => root.replaceWith(fallback()));
  return root;
}

/**
 * Вибір точки під час створення плану: клік або перетягування маркера → onChange(lat, lon) з 5 знаками (~1 м).
 * Точка приватна: її отримають лише організатор і підтверджені учасники.
 */
export function locationPicker({ lat = null, lon = null, onChange }) {
  const canvas = h('div', { class: 'leaflet-canvas leaflet-canvas-small', role: 'application', 'aria-label': 'Карта для вибору точки зустрічі. Клацни, щоб поставити точку.' });
  const status = h('p', { class: 'muted small', role: 'status' }, 'Завантажуємо карту…');
  const root = h('div', { class: 'stack' }, h('div', { class: 'map-frame' }, canvas), status);
  Promise.all([mapConfig(), loadLeaflet()]).then(([config, L]) => {
    if (!config.tiles) { status.textContent = 'Карта без підкладки недоступна: введи координати вручну.'; canvas.remove(); return; }
    const start = Number.isFinite(lat) && Number.isFinite(lon) ? [lat, lon] : [LVIV_CENTER.lat, LVIV_CENTER.lon];
    const map = L.map(canvas, { scrollWheelZoom: false }).setView(start, Number.isFinite(lat) ? 15 : 12);
    addTiles(L, map, config.tiles, () => { status.textContent = 'Підкладка недоступна: введи координати вручну.'; });
    let marker = null;
    const place = (latlng) => {
      const value = { lat: Number(latlng.lat.toFixed(5)), lon: Number(latlng.lng.toFixed(5)) };
      if (!marker) {
        marker = L.marker(latlng, { draggable: true, keyboard: true, icon: pinIcon(L, '•'), title: 'Точка зустрічі' }).addTo(map);
        marker.on('dragend', () => place(marker.getLatLng()));
      } else marker.setLatLng(latlng);
      onChange(value.lat, value.lon);
      status.textContent = `Точку обрано: ${value.lat}, ${value.lon}. Її побачать лише учасники.`;
    };
    if (Number.isFinite(lat) && Number.isFinite(lon)) place({ lat, lng: lon });
    else status.textContent = 'Клацни на карті, щоб поставити точку зустрічі. Маркер можна перетягнути.';
    map.on('click', (e) => place(e.latlng));
    setTimeout(() => map.invalidateSize(), 0);
  }).catch(() => { status.textContent = 'Карту не вдалося завантажити: введи координати вручну.'; canvas.remove(); });
  return root;
}
