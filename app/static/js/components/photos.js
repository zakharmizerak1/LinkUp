// Фото профілю (FR-014): аватар у картках, менеджер фото власника, галерея в публічному профілі.
// Файли не читаються в браузері: перевірку формату, розміру й метаданих виконує сервер, тут лише швидкі
// підказки (тип і розмір) до відправлення. Адреси зображень приймаємо тільки виду /api/photos/<id>.
import { districtInfo } from './district-line.js';
import { h, icon } from '../core/dom.js';
import { initials } from '../core/format.js';
import { photos as photosApi } from '../api/endpoints.js';
import { confirmDialog } from './dialog.js';
import { toast, toastError } from './toast.js';

const MAX_MB = 8;
const ACCEPT = 'image/jpeg,image/png,image/webp';
const PHOTO_URL = /^\/api\/photos\/[1-9]\d{0,9}(\?size=(thumb|full))?$/;

export const safePhotoUrl = (url) => (typeof url === 'string' && PHOTO_URL.test(url) ? url : null);

/** Аватар: фото, якщо сервер його показує, інакше ініціал. */
/** Аватар: фото або ініціали. Без фото квадрат фарбується кольором лінії району людини (концепція C). */
export function avatarEl(name, url, size = '', districtId = null) {
  const src = safePhotoUrl(url);
  const line = src ? null : districtInfo(districtId);
  return h('span', { class: `avatar${size ? ` avatar-${size}` : ''}${line ? ` on-line line-${line.slug}` : ''}`, 'aria-hidden': 'true' },
    src ? h('img', { src, alt: '', loading: 'lazy', decoding: 'async' }) : initials(name));
}

function preflight(file) {
  if (!file) return 'Файл не обрано.';
  if (!ACCEPT.split(',').includes(file.type)) return 'Підтримуються лише JPEG, PNG і WebP.';
  if (file.size > MAX_MB * 1024 * 1024) return `Файл завеликий: максимум ${MAX_MB} МБ.`;
  return '';
}

function filePicker(label, onFile, { primary = false } = {}) {
  const input = h('input', { type: 'file', accept: ACCEPT, class: 'visually-hidden', tabindex: '-1' });
  const button = h('button', { type: 'button', class: `btn ${primary ? 'btn-secondary' : 'btn-ghost'} btn-sm` }, icon('camera', 'icon icon-sm'), label);
  button.addEventListener('click', () => input.click());
  input.addEventListener('change', () => {
    const [file] = input.files;
    input.value = '';
    if (file) onFile(file, button);
  });
  return h('span', {}, input, button);
}

/**
 * Менеджер фото власника: аватар + до 5 фото галереї (додати, змінити порядок, видалити).
 * @param {{ name: string, onAvatar?: (photo: object|null) => void, avatarOnly?: boolean }} options
 */
export function photoManager({ name, onAvatar, avatarOnly = false }) {
  const status = h('p', { class: 'muted small', role: 'status', 'aria-live': 'polite' });
  const avatarBox = h('div', { class: 'photo-avatar-row' });
  const gallery = h('ul', { class: 'photo-grid', role: 'list', 'aria-label': 'Фото профілю' });
  const galleryHead = h('div', { class: 'photo-gallery-head' });
  let state = { avatar: null, gallery: [], limit: 5 };

  const run = async (button, label, task) => {
    status.textContent = label;
    button?.setAttribute('aria-busy', 'true');
    if (button) button.disabled = true;
    try {
      await task();
      status.textContent = '';
    } catch (error) {
      status.textContent = '';
      toastError(error.message);
    } finally {
      if (button?.isConnected) { button.disabled = false; button.removeAttribute('aria-busy'); }
    }
  };

  const upload = (kind) => (file, button) => {
    const problem = preflight(file);
    if (problem) { toastError(problem); return; }
    run(button, 'Завантажуємо фото…', async () => {
      const photo = kind === 'avatar' ? await photosApi.uploadAvatar(file) : await photosApi.upload(file);
      if (kind === 'avatar') { state.avatar = photo; onAvatar?.(photo); } else state.gallery.push(photo);
      draw();
      toast(kind === 'avatar' ? 'Аватар оновлено' : 'Фото додано');
    });
  };

  const remove = (photo, button) => run(button, '', async () => {
    const ok = await confirmDialog({ title: 'Видалити фото?', message: 'Фото зникне з профілю назавжди.', confirmLabel: 'Видалити', danger: true });
    if (!ok) return;
    await photosApi.remove(photo.id);
    if (photo.kind === 'avatar') { state.avatar = null; onAvatar?.(null); } else state.gallery = state.gallery.filter((p) => p.id !== photo.id);
    draw();
    toast('Фото видалено');
  });

  const move = (index, delta, button) => run(button, 'Змінюємо порядок…', async () => {
    const ids = state.gallery.map((p) => p.id);
    const [moved] = ids.splice(index, 1);
    ids.splice(index + delta, 0, moved);
    state = await photosApi.reorder(ids);
    draw();
    gallery.querySelectorAll('li')[index + delta]?.querySelector(`[data-move="${delta}"]:not([disabled])`)?.focus();
  });

  function draw() {
    avatarBox.replaceChildren(
      avatarEl(name, state.avatar?.thumb_url, 'xl'),
      h('div', { class: 'stack-xs' },
        h('strong', {}, 'Аватар'),
        h('p', { class: 'muted small' }, 'Видно всім, хто бачить твою картку. JPEG, PNG або WebP до 8 МБ; метадані й геотеги прибираємо.'),
        h('div', { class: 'row-wrap' },
          filePicker(state.avatar ? 'Замінити' : 'Додати аватар', upload('avatar'), { primary: true }),
          state.avatar ? h('button', { type: 'button', class: 'btn btn-ghost btn-sm', on: { click: (e) => remove(state.avatar, e.currentTarget) } }, icon('trash-2', 'icon icon-sm'), 'Видалити') : null)));
    if (avatarOnly) return;
    const full = state.gallery.length >= state.limit;
    galleryHead.replaceChildren(
      h('div', {}, h('strong', {}, `Фото (${state.gallery.length} з ${state.limit})`),
        h('p', { class: 'muted small' }, 'Інші бачать їх, лише якщо в «Приватності» ввімкнено показ фото.')),
      full ? h('p', { class: 'muted small' }, 'Досягнуто ліміту. Видали фото, щоб додати нове.') : filePicker('Додати фото', upload('gallery')));
    gallery.replaceChildren(...state.gallery.map((photo, index) => h('li', { class: 'photo-tile' },
      h('img', { src: safePhotoUrl(photo.thumb_url), alt: `Фото ${index + 1}`, loading: 'lazy', decoding: 'async', width: 320, height: 320 }),
      h('div', { class: 'photo-tile-actions' },
        h('button', { type: 'button', class: 'btn btn-icon btn-ghost btn-sm', 'aria-label': `Перемістити фото ${index + 1} раніше`, disabled: index === 0, dataset: { move: '-1' }, on: { click: (e) => move(index, -1, e.currentTarget) } }, icon('arrow-left', 'icon icon-sm')),
        h('button', { type: 'button', class: 'btn btn-icon btn-ghost btn-sm', 'aria-label': `Перемістити фото ${index + 1} пізніше`, disabled: index === state.gallery.length - 1, dataset: { move: '1' }, on: { click: (e) => move(index, 1, e.currentTarget) } }, icon('arrow-right', 'icon icon-sm')),
        h('button', { type: 'button', class: 'btn btn-icon btn-ghost btn-sm', 'aria-label': `Видалити фото ${index + 1}`, on: { click: (e) => remove(photo, e.currentTarget) } }, icon('trash-2', 'icon icon-sm'))))));
  }

  const root = h('section', { class: 'stack panel photo-manager', 'aria-labelledby': 'photos-title' },
    h('h2', { id: 'photos-title', class: 'h3' }, avatarOnly ? 'Фото профілю' : 'Фото'),
    avatarBox, avatarOnly ? null : galleryHead, avatarOnly ? null : gallery, status);
  draw();
  photosApi.mine().then((data) => { state = data; draw(); onAvatar?.(data.avatar); })
    .catch((error) => { status.textContent = error.message; });
  return root;
}

/** Галерея в чужому профілі (порожня, якщо людина не ввімкнула показ фото). */
export function galleryFor(userId) {
  const root = h('section', { class: 'stack', 'aria-labelledby': 'gallery-title', hidden: true });
  photosApi.ofUser(userId).then((data) => {
    const items = Array.isArray(data?.gallery) ? data.gallery : [];
    if (!items.length) return;
    root.append(h('h2', { id: 'gallery-title', class: 'h3' }, 'Фото'),
      h('ul', { class: 'photo-grid', role: 'list' }, items.map((photo, i) => h('li', { class: 'photo-tile' },
        h('a', { href: safePhotoUrl(photo.url), target: '_blank', rel: 'noopener', 'aria-label': `Відкрити фото ${i + 1}` },
          h('img', { src: safePhotoUrl(photo.thumb_url), alt: `Фото ${i + 1}`, loading: 'lazy', decoding: 'async', width: 320, height: 320 }))))));
    root.hidden = false;
  }).catch(() => { /* без фото профіль лишається повним */ });
  return root;
}
