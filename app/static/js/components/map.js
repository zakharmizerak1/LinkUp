// Інтерактивна карта на Leaflet (бібліотека лежить у /static/vendor, без зовнішніх скриптів).
// Підкладку (тайли) надає OpenStreetMap. Сервер сам вирішує, яку точку віддати:
// point.exact = true — точне місце (організатор і прийняті учасники), інакше — центр району.
import { h } from '../core/dom.js';
import { formatDate, formatTime } from '../core/format.js';
import { activityHref } from './activity-card.js';

const LEAFLET = '/static/vendor/leaflet-1.9.4';
const TILES = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png';
const ATTRIBUTION = '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>';
export const LVIV_CENTER = { lat: 49.8397, lon: 24.0297 };

let leafletPromise = null;

/** Завантажує Leaflet один раз, лише коли карта справді потрібна. */
function loadLeaflet() {
  leafletPromise ||= new Promise((resolve, reject) => {
    document.head.append(h('link', { rel: 'stylesheet', href: `${LEAFLET}/leaflet.css` }));
    const script = h('script', { src: `${LEAFLET}/leaflet.js` });
    script.addEventListener('load', () => resolve(window.L));
    script.addEventListener('error', reject);
    document.head.append(script);
  });
  return leafletPromise;
}

function createMap(L, canvas, center, zoom) {
  const map = L.map(canvas, { scrollWheelZoom: false }).setView([center.lat, center.lon], zoom);
  // OpenStreetMap вимагає Referer; сайт загалом надсилає його лише на свої адреси (Referrer-Policy: same-origin).
  L.tileLayer(TILES, { maxZoom: 18, attribution: ATTRIBUTION, referrerPolicy: 'strict-origin-when-cross-origin' }).addTo(map);
  setTimeout(() => map.invalidateSize(), 0);
  return map;
}

// Текст маркера — лише число, яке ми формуємо самі, тому HTML тут безпечний.
const pin = (L, label, approximate) => L.divIcon({
  className: `map-pin${approximate ? ' map-pin-approx' : ''}`,
  html: `<span>${Number(label)}</span>`, iconSize: [30, 30], iconAnchor: [15, 15], popupAnchor: [0, -14],
});

function frame(label, extraClass = '') {
  const canvas = h('div', { class: `leaflet-canvas ${extraClass}`, role: 'region', 'aria-label': label });
  const note = h('p', { class: 'muted small' });
  const root = h('section', { class: 'map stack', 'aria-label': label }, h('div', { class: 'map-frame' }, canvas), note);
  return { canvas, note, root };
}

/** Карта списку активностей. Активності з однаковою точкою (центр району) об'єднуються в один маркер. */
export function activitiesMap(items) {
  const { canvas, note, root } = frame('Активності на карті. Список нижче дублює карту для клавіатури.');
  const groups = new Map();
  for (const activity of items) {
    const key = `${activity.point.lat},${activity.point.lon}`;
    if (!groups.has(key)) groups.set(key, { point: activity.point, items: [] });
    groups.get(key).items.push(activity);
  }
  const list = h('ol', { class: 'map-list' }, items.map((a) => h('li', {},
    h('a', { href: activityHref(a.id) }, a.title),
    h('span', { class: 'muted small' }, ` · ${formatDate(a.starts_at)}, ${formatTime(a.starts_at)}`))));
  root.append(list);
  note.textContent = 'Точне місце бачать лише організатор і учасники, решта — центр району.';

  loadLeaflet().then((L) => {
    const map = createMap(L, canvas, LVIV_CENTER, 12);
    const bounds = [];
    for (const group of groups.values()) {
      const { lat, lon, exact } = group.point;
      if (!exact) L.circle([lat, lon], { radius: 700, className: 'map-area', interactive: false }).addTo(map);
      const popup = h('ul', { class: 'map-popup-list', role: 'list' }, group.items.map((a) => h('li', {},
        h('a', { href: activityHref(a.id) }, a.title),
        h('span', { class: 'muted small' }, ` · ${formatDate(a.starts_at)}`))));
      L.marker([lat, lon], { icon: pin(L, group.items.length, !exact), title: group.items[0].title, keyboard: true })
        .bindPopup(popup, { maxWidth: 280 }).addTo(map);
      bounds.push([lat, lon]);
    }
    if (bounds.length > 1) map.fitBounds(bounds, { padding: [32, 32], maxZoom: 14 });
  }).catch(() => { canvas.remove(); note.textContent = 'Карту не вдалося завантажити. Скористайся списком.'; });
  return root;
}

/** Одна точка на сторінці активності. */
export function pointMap(point, title) {
  const { canvas, note, root } = frame(`Місце на карті: ${title}`, 'leaflet-canvas-small');
  note.textContent = point.exact ? 'Точне місце зустрічі. Його бачать лише організатор і учасники.' : 'Показано центр району. Точне місце бачать учасники.';
  loadLeaflet().then((L) => {
    const map = createMap(L, canvas, point, point.exact ? 15 : 13);
    if (point.exact) L.marker([point.lat, point.lon], { icon: pin(L, 1, false), title }).addTo(map);
    else L.circle([point.lat, point.lon], { radius: 700, className: 'map-area', interactive: false }).addTo(map);
  }).catch(() => { canvas.remove(); note.textContent = 'Карту не вдалося завантажити.'; });
  return root;
}

/** Вибір точки зустрічі у формі: клік по карті або перетягування маркера → onChange(lat, lon). */
export function pointPicker({ lat, lon, onChange }) {
  const { canvas, note, root } = frame('Карта для вибору точки зустрічі', 'leaflet-canvas-small');
  note.textContent = 'Клацни на карті, щоб поставити точку. Маркер можна перетягнути.';
  loadLeaflet().then((L) => {
    const start = lat != null ? { lat, lon } : LVIV_CENTER;
    const map = createMap(L, canvas, start, lat != null ? 15 : 12);
    let marker = null;
    const place = (latlng) => {
      const value = [Number(latlng.lat.toFixed(5)), Number(latlng.lng.toFixed(5))];
      if (!marker) {
        marker = L.marker(latlng, { draggable: true, icon: pin(L, 1, false), title: 'Точка зустрічі' }).addTo(map);
        marker.on('dragend', () => place(marker.getLatLng()));
      } else marker.setLatLng(latlng);
      onChange(...value);
      note.textContent = `Точку обрано: ${value.join(', ')}. Її побачать лише учасники.`;
    };
    if (lat != null) place({ lat, lng: lon });
    map.on('click', (event) => place(event.latlng));
  }).catch(() => { canvas.remove(); note.textContent = 'Карту не вдалося завантажити: введи координати вручну.'; });
  return root;
}
