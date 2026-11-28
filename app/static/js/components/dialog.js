// Модальні вікна на нативному <dialog>: на desktop — по центру, на мобільному — аркуш знизу (CSS).
// Фокус: усередину при відкритті, назад на кнопку-тригер при закритті. Esc закриває (нативно).
import { h, icon, uid } from '../core/dom.js';

/**
 * openDialog({ title, body: Node|Node[], actions?: Node[], onClose? }) → { dialog, close }
 */
export function openDialog({ title, description, body = [], actions = [], onClose, labelledBy } = {}) {
  const trigger = document.activeElement;
  const titleId = labelledBy || uid('dialog-title');
  const descId = description ? uid('dialog-desc') : null;
  const closeBtn = h('button', { type: 'button', class: 'btn btn-icon btn-ghost', 'aria-label': 'Закрити' }, icon('x'));
  const dialog = h('dialog', { class: 'dialog', 'aria-labelledby': titleId, 'aria-describedby': descId },
    h('div', { class: 'dialog-inner' },
      h('div', { class: 'dialog-head' },
        h('div', { class: 'stack', style: null },
          h('h2', { id: titleId }, title),
          description ? h('p', { id: descId, class: 'muted' }, description) : null),
        closeBtn),
      body,
      actions.length ? h('div', { class: 'dialog-actions' }, actions) : null));

  const close = () => dialog.close();
  closeBtn.addEventListener('click', close);
  // Клік по затемненню закриває
  dialog.addEventListener('click', (event) => { if (event.target === dialog) close(); });
  dialog.addEventListener('close', () => {
    onClose?.();
    setTimeout(() => dialog.remove(), 220);
    if (trigger instanceof HTMLElement && trigger.isConnected) trigger.focus();
  });
  document.body.append(dialog);
  dialog.showModal();
  const firstField = dialog.querySelector('input:not([type=hidden]), select, textarea');
  (firstField || dialog.querySelector('h2'))?.focus?.();
  return { dialog, close };
}

/** Підтвердження небезпечної дії замість window.confirm(). Повертає Promise<boolean>. */
export function confirmDialog({ title, message, confirmLabel = 'Підтвердити', danger = false }) {
  return new Promise((resolve) => {
    let result = false;
    const cancel = h('button', { type: 'button', class: 'btn btn-secondary' }, 'Скасувати');
    const ok = h('button', { type: 'button', class: `btn ${danger ? 'btn-danger' : 'btn-primary'}` }, confirmLabel);
    const { close } = openDialog({
      title,
      body: [h('p', {}, message)],
      actions: [cancel, ok],
      onClose: () => resolve(result),
    });
    cancel.addEventListener('click', close);
    ok.addEventListener('click', () => { result = true; close(); });
    cancel.focus();
  });
}
