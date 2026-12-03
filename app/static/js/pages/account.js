// Підтвердження email і відновлення пароля (FR-004, FR-006).
// Посилання з листа має вигляд /verify-email#token=… або /reset-password#token=…: токен у фрагменті не йде на сервер
// під час завантаження сторінки й не потрапляє в Referer. Сторінка одразу прибирає його з адреси та історії браузера.
import { h, icon } from '../core/dom.js';
import { auth as authApi } from '../api/endpoints.js';
import { field, validate, showServerError, formError, submitButton, withBusy } from '../components/form.js';
import { brandLogo } from '../components/layout.js';
import { passwordField } from './auth.js';
import { takeFragmentToken } from '../core/url.js';

function shell(container, titleId, ...children) {
  container.append(h('section', { class: 'welcome-shell auth-shell' },
    h('div', { class: 'welcome-top' }, brandLogo()),
    h('div', { class: 'welcome-card auth-card', 'aria-labelledby': titleId }, ...children)));
}

function outcome(iconName, title, text, action) {
  return h('div', { class: 'stack check-mail' },
    icon(iconName, 'icon icon-lg'), h('h1', { id: 'auth-title', tabindex: '-1' }, title), h('p', {}, text), action);
}

const loginLink = (label = 'Увійти') => h('a', { class: 'btn btn-primary btn-block', href: '/welcome?auth=login' }, label);
const newLinkAction = () => h('a', { class: 'btn btn-secondary btn-block', href: '/forgot-password' }, 'Отримати нове посилання');

export function renderForgotPassword(container) {
  const errorBox = formError();
  const email = field({ label: 'Email', name: 'email', type: 'email', required: true, maxlength: 255, autocomplete: 'email', inputmode: 'email', spellcheck: 'false' });
  const submit = submitButton('Надіслати посилання', { block: true });
  const form = h('form', { class: 'stack', novalidate: true }, email.el, errorBox, submit);
  shell(container, 'auth-title',
    h('h1', { id: 'auth-title' }, 'Відновлення пароля'),
    h('p', { class: 'muted' }, 'Вкажи email акаунта. Ми надішлемо одноразове посилання для встановлення нового пароля.'),
    form,
    h('p', { class: 'auth-switch' }, 'Згадав(-ла)? ', h('a', { href: '/welcome?auth=login' }, 'Увійти')));
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!validate(form)) return;
    const address = form.elements.email.value.trim();
    try {
      await withBusy(submit, () => authApi.requestReset(address));
      const card = container.querySelector('.auth-card');
      card.replaceChildren(outcome('mail', 'Перевір пошту',
        'Якщо для цієї адреси є акаунт, ми надіслали лист із посиланням. Воно одноразове й діє 30 хвилин. Не бачиш листа? Перевір папку «Спам».',
        loginLink('До входу')));
      card.querySelector('h1')?.focus();
    } catch (error) {
      showServerError(form, error);
    }
  });
}

export function renderResetPassword(container) {
  const token = takeFragmentToken();
  if (!token) {
    shell(container, 'auth-title', outcome('circle-alert', 'Посилання неповне',
      'Відкрий посилання з листа повністю або запроси новий лист.', newLinkAction()));
    return;
  }
  const errorBox = formError();
  const password = passwordField({ name: 'new_password', label: 'Новий пароль', minlength: 10, autocomplete: 'new-password',
    hint: 'Щонайменше 10 символів. Після зміни всі сесії буде завершено.' });
  const repeat = field({ type: 'password', name: 'repeat', label: 'Повтори пароль', required: true, minlength: 10, maxlength: 128, autocomplete: 'new-password' });
  const submit = submitButton('Зберегти пароль', { block: true });
  const form = h('form', { class: 'stack', novalidate: true }, password.el, repeat.el, errorBox, submit);
  shell(container, 'auth-title', h('h1', { id: 'auth-title' }, 'Новий пароль'), form);
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!validate(form)) return;
    const value = form.elements.new_password.value;
    if (value !== form.elements.repeat.value) {
      showServerError(form, { message: 'Паролі не збігаються.', fields: { repeat: 'Паролі не збігаються.' } });
      return;
    }
    try {
      await withBusy(submit, () => authApi.confirmReset(token, value));
      const card = container.querySelector('.auth-card');
      card.replaceChildren(outcome('shield-check', 'Пароль змінено', 'Усі попередні сесії завершено. Увійди з новим паролем.', loginLink()));
      card.querySelector('h1')?.focus();
    } catch (error) {
      form.elements.new_password.value = '';
      form.elements.repeat.value = '';
      if (error.code === 'invalid_token') {
        const card = container.querySelector('.auth-card');
        card.replaceChildren(outcome('circle-alert', 'Посилання не діє', error.message, newLinkAction()));
        return;
      }
      showServerError(form, error);
    }
  });
}

export async function renderVerifyEmail(container) {
  const token = takeFragmentToken();
  const status = h('div', { class: 'stack check-mail', 'aria-live': 'polite' },
    icon('loader-circle', 'icon icon-lg spin'), h('h1', { id: 'auth-title' }, 'Підтверджуємо email…'));
  shell(container, 'auth-title', status);
  const show = (node) => { status.replaceWith(node); node.querySelector('h1')?.focus(); };
  if (!token) {
    show(outcome('circle-alert', 'Посилання неповне', 'Відкрий посилання з листа повністю або увійди, щоб надіслати лист ще раз.', loginLink()));
    return;
  }
  try {
    const result = await authApi.verifyEmail(token);
    show(outcome('shield-check', 'Email підтверджено', result?.detail || 'Тепер можна увійти.', loginLink()));
  } catch (error) {
    show(outcome('circle-alert', 'Посилання не діє',
      error.code === 'invalid_token' ? `${error.message} Для цього спробуй увійти: ми запропонуємо надіслати лист ще раз.` : error.message,
      loginLink('До входу')));
  }
}
