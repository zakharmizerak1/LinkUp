// Кнопка однієї дії з API: «Прийняти», «Видалити», «Заблокувати»…
// Поки запит виконується, кнопка вимкнена (без подвійних кліків). Помилку показує тост.
import { h } from '../core/dom.js';
import { confirmDialog } from './dialog.js';
import { toastError } from './toast.js';

/**
 * actionButton('Видалити', 'btn btn-ghost', () => api(...), reload, 'Точно видалити?')
 * @param {() => Promise} action запит до API
 * @param {() => void} done що зробити після успіху (зазвичай перезавантажити список)
 * @param {string} [confirmText] якщо задано — спершу діалог підтвердження
 */
export function actionButton(label, className, action, done, confirmText) {
  const button = h('button', { type: 'button', class: className }, label);
  button.addEventListener('click', async () => {
    if (confirmText && !(await confirmDialog({ title: label, message: confirmText, confirmLabel: label, danger: true }))) return;
    button.disabled = true;
    try {
      await action();
      done();
    } catch (error) {
      toastError(error.message);
      button.disabled = false;
    }
  });
  return button;
}
