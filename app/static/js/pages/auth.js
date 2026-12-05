// Вхід і реєстрація (/login, /register). Після успіху сервер ставить HttpOnly cookie
// й повертає користувача та CSRF-токен — окремий запит сесії не потрібен.
import { h, icon } from '../core/dom.js';
import { getState, setState } from '../core/store.js';
import { navigate } from '../core/router.js';
import { safeNextPath } from '../core/url.js';
import { api, setCsrfToken } from '../api.js';
import { field, validate, showServerError, formError, submitButton, withBusy } from '../components/form.js';
import { toast } from '../components/toast.js';
import { brandLogo } from '../components/layout.js';

export function passwordField(options) {
  const f = field({ type: 'password', name: 'password', label: 'Пароль', required: true, maxlength: 128, ...options });
  const toggle = h('button', { type: 'button', class: 'btn btn-icon btn-ghost', 'aria-label': 'Показати пароль', 'aria-pressed': 'false' }, icon('eye'));
  toggle.addEventListener('click', () => {
    const show = f.input.type === 'password';
    f.input.type = show ? 'text' : 'password';
    toggle.setAttribute('aria-pressed', String(show));
    toggle.setAttribute('aria-label', show ? 'Сховати пароль' : 'Показати пароль');
    toggle.replaceChildren(icon(show ? 'eye-off' : 'eye'));
  });
  const group = h('div', { class: 'input-group' });
  f.input.replaceWith(group);
  group.append(f.input, toggle);
  return f;
}

/** Після входу чи реєстрації: запам'ятати користувача й токен. */
function signedIn(session) {
  setCsrfToken(session.csrf_token);
  setState({ me: session.user });
}

// FR-01: район обов'язковий. Порожній перший варіант змушує зробити вибір (перевірка required).
const districtOptions = () => [{ value: '', label: 'Обери район' }, ...getState().districts.map((d) => ({ value: d.id, label: d.name }))];

export function renderAuth(container, query, mode) {
  const signup = mode === 'register';
  const next = safeNextPath(query.get('next') || '') || '/';
  const fields = signup
    ? [
      field({ label: 'Ім’я', name: 'name', required: true, minlength: 2, maxlength: 60, autocomplete: 'given-name' }),
      field({ label: 'Email', name: 'email', type: 'email', required: true, maxlength: 254, autocomplete: 'email', hint: 'Email бачиш лише ти.' }),
      passwordField({ minlength: 8, autocomplete: 'new-password', hint: 'Щонайменше 8 символів.' }),
      field({ label: 'Дата народження', name: 'birth_date', type: 'date', required: true, hint: 'Іншим показуємо лише вік. Від 16 років.' }),
      field({ label: 'Район Львова', name: 'district_id', type: 'select', required: true, options: districtOptions(), hint: 'Іншим показуємо район, а не адресу.' }),
    ]
    : [
      field({ label: 'Email', name: 'email', type: 'email', required: true, maxlength: 254, autocomplete: 'email' }),
      passwordField({ autocomplete: 'current-password' }),
    ];
  const errorBox = formError();
  const submit = submitButton(signup ? 'Створити акаунт' : 'Увійти', { block: true });
  const form = h('form', { class: 'stack', novalidate: true }, fields.map((f) => f.el), errorBox, submit);
  const switchHref = `${signup ? '/login' : '/register'}${next !== '/' ? `?next=${encodeURIComponent(next)}` : ''}`;

  // Демонстраційна версія на хостингу може вимагати код запрошення — тоді показуємо ще одне поле.
  let invite = null;
  if (signup) {
    api('/auth/registration').then(({ invite_required: required }) => {
      if (!required) return;
      invite = field({ label: 'Код запрошення', name: 'invite_code', required: true, maxlength: 100, autocomplete: 'off', hint: 'Демоверсія: код дає автор проєкту.' });
      errorBox.before(invite.el);
    }).catch(() => {});
  }

  container.append(h('section', { class: 'welcome-shell auth-shell' },
    h('div', { class: 'welcome-top' }, brandLogo()),
    h('div', { class: 'welcome-card auth-card', 'aria-labelledby': 'auth-title' },
      h('h1', { id: 'auth-title' }, signup ? 'Створи акаунт' : 'Увійти в LinkUp'),
      h('p', { class: 'muted' }, signup ? 'Кілька полів — і можна шукати компанію.' : 'Раді бачити знову.'),
      form,
      h('p', { class: 'auth-switch' }, signup ? 'Вже маєш акаунт? ' : 'Немає акаунта? ',
        h('a', { href: switchHref }, signup ? 'Увійти' : 'Зареєструватися')))));

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!validate(form)) return;
    const value = (name) => form.elements[name].value.trim();
    const body = signup
      ? { name: value('name'), email: value('email').toLowerCase(), password: form.elements.password.value,
        birth_date: value('birth_date'), district_id: Number(value('district_id')), invite_code: invite ? value('invite_code') : '' }
      : { email: value('email').toLowerCase(), password: form.elements.password.value };
    try {
      const session = await withBusy(submit, () => api(signup ? '/auth/register' : '/auth/login', { method: 'POST', body }));
      signedIn(session);
      toast(signup ? 'Акаунт створено. Додай інтереси в профілі.' : `Привіт, ${session.user.name}!`);
      navigate(signup ? '/profile' : next, { replace: true });
    } catch (error) {
      showServerError(form, error);
    }
  });
}
