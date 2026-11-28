// Інтерактивність сторінки-вітрини дизайн-системи: тема, демонстрація діалогу й тостів.
import { getTheme, setTheme } from './core/theme.js';
import { openDialog } from './components/dialog.js';
import { toast, toastError } from './components/toast.js';
import { h } from './core/dom.js';

for (const radio of document.querySelectorAll('input[name="theme"]')) {
  radio.checked = radio.value === getTheme();
  radio.addEventListener('change', () => setTheme(radio.value));
}

document.addEventListener('click', (event) => {
  const demo = event.target.closest('[data-demo]')?.dataset.demo;
  if (demo === 'toast') toast('Зміни збережено');
  if (demo === 'toast-error') toastError('Не вдалося зберегти. Спробуй ще раз.');
  if (demo === 'dialog') {
    const cancel = h('button', { type: 'button', class: 'btn btn-secondary' }, 'Скасувати');
    const ok = h('button', { type: 'button', class: 'btn btn-danger' }, 'Скасувати план');
    const { close } = openDialog({
      title: 'Скасувати план?',
      body: [h('p', {}, 'Так виглядає підтвердження небезпечної дії. На мобільному діалог відкривається аркушем знизу.')],
      actions: [cancel, ok],
    });
    cancel.addEventListener('click', close);
    ok.addEventListener('click', close);
  }
});
