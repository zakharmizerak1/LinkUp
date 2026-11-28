// Форматування дат, чисел і статусів. Чисті функції без DOM — тестуються через `node --test`.
//
// Модель часу (SEC-017, REQ-04):
//   * сервер зберігає момент часу в UTC і віддає ISO 8601; старий API — без суфікса зони,
//     тому рядок без зміщення трактуємо як UTC;
//   * користувач вводить і бачить місцевий час Львова (Europe/Kyiv) з урахуванням літнього/зимового часу;
//   * на сервер надсилаємо UTC з суфіксом `Z`. Жодних «+3 години» — зміщення визначає база часових зон браузера.

export const TIME_ZONE = 'Europe/Kyiv';
const LOCALE = 'uk-UA';

/** Перетворює рядок дати з API на Date. Рядок без зони — UTC. */
export function parseApiDate(value) {
  if (value instanceof Date) return new Date(value.getTime());
  if (typeof value !== 'string' || !value) return null;
  const hasZone = /(Z|[+-]\d{2}:?\d{2})$/i.test(value);
  const date = new Date(hasZone ? value : `${value}Z`);
  return Number.isNaN(date.getTime()) ? null : date;
}

const partsFormatter = new Intl.DateTimeFormat('en-CA', {
  timeZone: TIME_ZONE,
  year: 'numeric', month: '2-digit', day: '2-digit',
  hour: '2-digit', minute: '2-digit', second: '2-digit',
  hourCycle: 'h23',
});

/** Частини дати й часу в Києві для заданого моменту. */
export function kyivParts(date) {
  const out = {};
  for (const { type, value } of partsFormatter.formatToParts(date)) {
    if (type !== 'literal') out[type] = Number(value);
  }
  return out;
}

/** Зміщення Києва від UTC у хвилинах для заданого моменту (+120 узимку, +180 улітку). */
export function kyivOffsetMinutes(date) {
  const p = kyivParts(date);
  const asUtc = Date.UTC(p.year, p.month - 1, p.day, p.hour, p.minute, p.second);
  return Math.round((asUtc - Math.floor(date.getTime() / 1000) * 1000) / 60000);
}

/**
 * Місцевий час Києва ("2026-12-01T18:30" з <input type="datetime-local">) → момент часу (Date).
 * Неіснуючий час (весняний перехід) зсувається вперед; неоднозначний (осінній перехід) — раніший момент.
 */
export function kyivLocalToDate(localValue) {
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2}))?$/.exec(localValue || '');
  if (!m) return null;
  const [, y, mo, d, h, mi, s = '0'] = m;
  const wall = Date.UTC(+y, +mo - 1, +d, +h, +mi, +s);
  const fits = (t) => { const p = kyivParts(new Date(t)); return p.hour === +h && p.minute === +mi; };
  // Кандидати: місцевий час мінус зимове або літнє зміщення.
  const candidates = [...new Set([
    wall - kyivOffsetMinutes(new Date(wall)) * 60000,
    wall - kyivOffsetMinutes(new Date(wall - 3 * 3600000)) * 60000,
    wall - kyivOffsetMinutes(new Date(wall + 3 * 3600000)) * 60000,
  ])].sort((a, b) => a - b);
  const valid = candidates.filter(fits);
  if (valid.length) return new Date(valid[0]);
  // Такого місцевого часу не існує (03:30 у ніч переходу на літній час) — переносимо на годину пізніше.
  return new Date(candidates[candidates.length - 1]);
}

/** Місцевий час Києва → ISO 8601 в UTC із `Z` для API. */
export function kyivLocalToUtcIso(localValue) {
  const date = kyivLocalToDate(localValue);
  return date ? date.toISOString().replace(/\.\d{3}Z$/, 'Z') : null;
}

/** Момент з API → значення для <input type="datetime-local"> у часі Києва. */
export function toKyivInputValue(value) {
  const date = parseApiDate(value);
  if (!date) return '';
  const p = kyivParts(date);
  const pad = (n) => String(n).padStart(2, '0');
  return `${p.year}-${pad(p.month)}-${pad(p.day)}T${pad(p.hour)}:${pad(p.minute)}`;
}

/** Межі календарного дня Києва ("2026-12-01") у UTC для фільтрів from_date / to_date. */
export function kyivDayBoundsUtc(day) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(day || '')) return null;
  const iso = (d) => d.toISOString().replace(/\.\d{3}Z$/, 'Z');
  return { from: iso(kyivLocalToDate(`${day}T00:00`)), to: iso(kyivLocalToDate(`${day}T23:59:59`)) };
}

const fmt = (options) => new Intl.DateTimeFormat(LOCALE, { timeZone: TIME_ZONE, ...options });
const timeFmt = fmt({ hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
const dateFmt = fmt({ weekday: 'short', day: 'numeric', month: 'long' });
const longFmt = fmt({ weekday: 'long', day: 'numeric', month: 'long' });
const dowFmt = fmt({ weekday: 'short' });
const monFmt = fmt({ month: 'short' });
const dayFmt = fmt({ day: 'numeric' });
const shortDateFmt = fmt({ day: 'numeric', month: 'short', year: 'numeric' });

export const formatTime = (value) => { const d = parseApiDate(value); return d ? timeFmt.format(d) : ''; };
export const formatDate = (value) => { const d = parseApiDate(value); return d ? dateFmt.format(d) : ''; };
export const formatLongDate = (value) => { const d = parseApiDate(value); return d ? longFmt.format(d) : ''; };
export const formatShortDate = (value) => { const d = parseApiDate(value); return d ? shortDateFmt.format(d) : ''; };
export function dateStamp(value) {
  const d = parseApiDate(value);
  if (!d) return { dow: '', day: '', mon: '' };
  return { dow: dowFmt.format(d).replace('.', ''), day: dayFmt.format(d), mon: monFmt.format(d).replace('.', '') };
}

/** Українська множина: plural(5, ['місце', 'місця', 'місць']) → 'місць'. */
export function plural(n, [one, few, many]) {
  const abs = Math.abs(n) % 100;
  const last = abs % 10;
  if (abs > 10 && abs < 20) return many;
  if (last === 1) return one;
  if (last >= 2 && last <= 4) return few;
  return many;
}
export const count = (n, forms) => `${n} ${plural(n, forms)}`;

export function initials(name) {
  const clean = String(name || '').trim();
  return clean ? clean[0].toLocaleUpperCase(LOCALE) : '?';
}

const REQUEST_STATUS = {
  pending: { label: 'Очікує рішення', tone: 'warning' },
  accepted: { label: 'Прийнято', tone: 'success' },
  rejected: { label: 'Відхилено', tone: 'danger' },
  withdrawn: { label: 'Відкликано', tone: 'neutral' },
  closed: { label: 'Закрито', tone: 'neutral' },
  left: { label: 'Ти вийшов(-ла)', tone: 'neutral' },
  removed: { label: 'Вилучено організатором', tone: 'neutral' },
};
export const requestStatus = (status) => REQUEST_STATUS[status] || { label: 'Невідомий стан', tone: 'neutral' };

const ACTIVITY_STATUS = {
  open: { label: 'Відкрито', tone: 'success' },
  completed: { label: 'Завершено', tone: 'neutral' },
  cancelled: { label: 'Скасовано', tone: 'danger' },
};
export const activityStatus = (status) => ACTIVITY_STATUS[status] || null;
