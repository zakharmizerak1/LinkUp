// Інтерактивна схематична карта планів (SVG, без зовнішніх тайлів і запитів).
// Приватність: маркери ставляться лише для планів, координати яких сервер віддав цьому користувачеві
// (організатор і підтверджені учасники, H-01). Решта планів не має точки й лише рахується в підписі.
// Центр пошуку показується приблизно (він уже округлений до ~100 м), точні координати не потрапляють у DOM-атрибути.
// Підкладку з вулицями не підключено: тайли сторонніх сервісів розкривали б область перегляду третій стороні;
// для неї потрібен погоджений або власний сервер тайлів.
import { h, icon } from '../core/dom.js';
import { mappable, project, mapViewBox, formatDistance, LVIV_CENTER } from '../core/social-model.js';
import { formatDate, formatTime } from '../core/format.js';
import { activityHref } from './activity-card.js';

const SVG = 'http://www.w3.org/2000/svg';
const svg = (tag, attrs = {}, ...children) => {
  const el = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs)) if (v !== null && v !== undefined) el.setAttribute(k, String(v));
  el.append(...children.filter(Boolean));
  return el;
};

/**
 * activityMap({ items, center?, radiusKm?, title }) → Node
 * center — { lat, lon } центру пошуку (уже округлений) або null; radiusKm — коло пошуку.
 */
export function schematicMap({ items = [], center = null, radiusKm = 0, title = 'Карта планів' }) {
  const origin = center || LVIV_CENTER;
  const points = mappable(items).map((a) => ({ a, ...project(a, origin) }));
  const hidden = items.length - points.length;
  const box = mapViewBox(points, radiusKm);
  let view = { ...box };

  const canvas = svg('svg', { class: 'map-canvas', role: 'img', 'aria-label': `${title}: ${points.length} точок`, viewBox: `${view.x} ${view.y} ${view.size} ${view.size}`, preserveAspectRatio: 'xMidYMid meet' });
  const grid = svg('g', { class: 'map-grid', 'aria-hidden': 'true' });
  const limit = Math.ceil(box.size);
  for (let km = -limit; km <= limit; km += 1) {
    grid.append(svg('line', { x1: km, y1: -limit, x2: km, y2: limit }), svg('line', { x1: -limit, y1: km, x2: limit, y2: km }));
  }
  canvas.append(grid);
  if (radiusKm > 0) canvas.append(svg('circle', { class: 'map-radius', cx: 0, cy: 0, r: radiusKm, 'aria-hidden': 'true' }));
  canvas.append(svg('g', { class: 'map-center', 'aria-hidden': 'true' },
    svg('circle', { cx: 0, cy: 0, r: 0.12 }), svg('text', { x: 0.2, y: -0.2 }, center ? 'центр пошуку' : 'центр Львова')));

  const popup = h('div', { class: 'map-popup card', hidden: true, role: 'dialog', 'aria-label': 'План на карті' });
  const show = (p) => {
    popup.replaceChildren(
      h('strong', {}, h('a', { href: activityHref(p.a.id) }, p.a.title)),
      h('span', { class: 'muted small' }, `${formatDate(p.a.starts_at)}, ${formatTime(p.a.starts_at)}`),
      Number.isFinite(p.a.distance_km) ? h('span', { class: 'badge badge-primary' }, formatDistance(p.a.distance_km)) : null);
    popup.hidden = false;
  };
  const markers = svg('g', { class: 'map-markers' });
  points.forEach((p, i) => {
    const marker = svg('g', { class: 'map-marker', tabindex: '0', role: 'button', 'aria-label': `${p.a.title}, ${formatDate(p.a.starts_at)}`, transform: `translate(${p.x} ${p.y})` },
      svg('circle', { r: 0.28 }), svg('text', { y: 0.1 }, String(i + 1)));
    marker.addEventListener('click', () => show(p));
    marker.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); show(p); } });
    markers.append(marker);
  });
  canvas.append(markers);

  // Масштаб і переміщення: кнопки, коліщатко, перетягування. Обмежено, щоб не загубити точки.
  const apply = () => canvas.setAttribute('viewBox', `${view.x} ${view.y} ${view.size} ${view.size}`);
  const zoom = (factor) => {
    const cx = view.x + view.size / 2; const cy = view.y + view.size / 2;
    view.size = Math.min(box.size * 2, Math.max(1, view.size * factor));
    view.x = cx - view.size / 2; view.y = cy - view.size / 2;
    apply();
  };
  canvas.addEventListener('wheel', (e) => { e.preventDefault(); zoom(e.deltaY > 0 ? 1.2 : 1 / 1.2); }, { passive: false });
  let drag = null;
  canvas.addEventListener('pointerdown', (e) => { if (e.target.closest('.map-marker')) return; drag = { x: e.clientX, y: e.clientY, vx: view.x, vy: view.y }; canvas.setPointerCapture(e.pointerId); });
  canvas.addEventListener('pointermove', (e) => {
    if (!drag) return;
    const scale = view.size / canvas.getBoundingClientRect().width;
    view.x = drag.vx - (e.clientX - drag.x) * scale; view.y = drag.vy - (e.clientY - drag.y) * scale;
    apply();
  });
  canvas.addEventListener('pointerup', () => { drag = null; });
  const control = (label, iconName, text, action) => h('button', { type: 'button', class: 'btn btn-secondary btn-sm', 'aria-label': label, on: { click: action } }, iconName ? icon(iconName, 'icon icon-sm') : null, text);
  const controls = h('div', { class: 'map-controls' },
    control('Наблизити', 'plus', null, () => zoom(1 / 1.5)),
    control('Віддалити', null, '−', () => zoom(1.5)),
    control('Показати все', null, 'Усе', () => { view = { ...box }; apply(); }));

  const list = h('ol', { class: 'map-list' }, points.map((p) => h('li', {},
    h('a', { href: activityHref(p.a.id) }, p.a.title),
    h('span', { class: 'muted small' }, ` · ${formatDate(p.a.starts_at)}${Number.isFinite(p.a.distance_km) ? ` · ${formatDistance(p.a.distance_km)}` : ''}`))));

  return h('section', { class: 'map stack', 'aria-label': title },
    h('div', { class: 'map-frame' }, canvas, controls, popup),
    h('p', { class: 'muted small' },
      points.length ? 'Точки показано лише для планів, точне місце яких тобі доступне. ' : 'Поки немає планів із доступною тобі точкою на карті. ',
      hidden > 0 ? `Ще ${hidden} без точки: їхнє місце бачать організатор і учасники. ` : '',
      'Схема без вулиць, клітинка — 1 км.'),
    points.length ? list : null);
}
