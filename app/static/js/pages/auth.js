// Вхід і реєстрація (/welcome?auth=login | /welcome?auth=signup[&next=/шлях]).
// Адреса повернення перевіряється safeNextPath — лише внутрішні сторінки (захист від відкритого перенаправлення).
import { h, icon } from '../core/dom.js';
import { setState } from '../core/store.js';
import { auth as authApi } from '../api/endpoints.js';
import { markSignedIn, getOnboardingDraft, clearOnboardingDraft, saveCategoryPrefs } from '../core/session.js';
import { safeNextPath } from '../core/url.js';
import { navigate } from '../core/router.js';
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

/** Картка «перевір пошту» з повторним надсиланням листа (відповідь сервера завжди нейтральна). */
export function checkMailPanel(email, { title = 'Перевір пошту', lead } = {}) {
  const status = h('p', { class: 'muted small', role: 'status', 'aria-live': 'polite' });
  const resend = h('button', { type: 'button', class: 'btn btn-secondary btn-block' }, 'Надіслати лист ще раз');
  resend.addEventListener('click', async () => {
    try {
      await withBusy(resend, () => authApi.resendVerification(email));
      status.textContent = 'Якщо адреса потребує підтвердження, новий лист уже в дорозі. Попереднє посилання більше не діє.';
    } catch (error) {
      status.textContent = error.message;
    }
  });
  return h('div', { class: 'stack check-mail', id: 'check-mail' },
    icon('mail', 'icon icon-lg'),
    h('h2', { tabindex: '-1' }, title),
    h('p', {}, lead || 'Ми надіслали лист на ', lead ? null : h('strong', {}, email), lead ? null : '. Перейди за посиланням у ньому, щоб підтвердити адресу, а потім увійди.'),
    h('p', { class: 'muted small' }, 'Посилання одноразове й діє 24 години. Не бачиш листа? Перевір папку «Спам».'),
    resend, status,
    h('a', { class: 'btn btn-ghost btn-block', href: '/welcome?auth=login' }, 'До входу'));
}

export async function finishSignIn(data, next) {
  markSignedIn(true);
  setState({ me: data.user });
  navigate(safeNextPath(next, '/'), { replace: true });
}

export function renderAuth(container, query) {
  const mode = query.get('auth') === 'signup' ? 'signup' : 'login';
  const next = safeNextPath(query.get('next') || '/', '/');
  const errorBox = formError();
  const fields = mode === 'signup'
    ? [
      field({ label: 'Ім’я', name: 'name', required: true, minlength: 2, maxlength: 80, autocomplete: 'given-name' }),
      field({ label: 'Email', name: 'email', type: 'email', required: true, maxlength: 255, autocomplete: 'email', inputmode: 'email', spellcheck: 'false' }),
      passwordField({ minlength: 10, autocomplete: 'new-password', hint: 'Щонайменше 10 символів. Найкраще працюють кілька слів, які легко запам’ятати.' }),
      field({ label: 'Місто', name: 'city', optional: true, maxlength: 100, autocomplete: 'address-level2', value: getOnboardingDraft().city || 'Львів' }),
    ]
    : [
      field({ label: 'Email', name: 'email', type: 'email', required: true, maxlength: 255, autocomplete: 'username', inputmode: 'email', spellcheck: 'false' }),
      passwordField({ autocomplete: 'current-password' }),
    ];
  const submit = submitButton(mode === 'signup' ? 'Створити акаунт' : 'Увійти', { block: true });
  const form = h('form', { class: 'stack', novalidate: true }, fields.map((f) => f.el), errorBox, submit);
  const switchHref = `/welcome?auth=${mode === 'signup' ? 'login' : 'signup'}${next !== '/' ? `&next=${encodeURIComponent(next)}` : ''}`;

  container.append(h('section', { class: 'welcome-shell auth-shell' },
    h('div', { class: 'welcome-top' }, brandLogo()),
    h('div', { class: 'welcome-card auth-card', 'aria-labelledby': 'auth-title' },
      h('h1', { id: 'auth-title' }, mode === 'signup' ? 'Створи акаунт' : 'Увійти в LinkUp'),
      h('p', { class: 'muted' }, mode === 'signup'
        ? 'Потрібен, щоб подавати заявки, створювати плани й писати в чатах.'
        : 'Продовж там, де зупинився(-лася).'),
      form,
      mode === 'login' ? h('p', { class: 'auth-switch' }, h('a', { href: '/forgot-password' }, 'Забув(-ла) пароль?')) : null,
      h('p', { class: 'auth-switch' }, mode === 'signup' ? 'Вже маєш акаунт? ' : 'Немає акаунта? ', h('a', { href: switchHref }, mode === 'signup' ? 'Увійти' : 'Зареєструватися')),
      mode === 'signup' ? h('p', { class: 'muted small' }, 'Хочеш спершу обрати інтереси? ', h('a', { href: '/welcome' }, 'Пройди коротку анкету')) : null)));

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!validate(form)) return;
    const email = form.elements.email.value.trim();
    const password = form.elements.password.value;
    try {
      if (mode === 'signup') {
        const draft = getOnboardingDraft();
        await withBusy(submit, () => authApi.register({
          name: form.elements.name.value.trim(), email, password,
          city: form.elements.city.value.trim(),
          interest_ids: Array.isArray(draft.interest_ids) ? draft.interest_ids : [],
        }));
        // Сервер відповідає однаково для нової й наявної адреси (SEC-007): далі — підтвердження з листа.
        if (Array.isArray(draft.category_ids)) saveCategoryPrefs(draft.category_ids);
        clearOnboardingDraft();
        const card = container.querySelector('.auth-card');
        card.replaceChildren(checkMailPanel(email));
        card.querySelector('h2')?.focus();
      } else {
        const data = await withBusy(submit, () => authApi.login({ email, password }));
        await finishSignIn(data, next);
        toast('З поверненням!');
      }
    } catch (error) {
      form.elements.password.value = '';
      if (error.code === 'email_unverified') {
        const card = container.querySelector('.auth-card');
        card.replaceChildren(checkMailPanel(email, { title: 'Підтвердь email', lead: error.message }));
        card.querySelector('h2')?.focus();
        return;
      }
      showServerError(form, error);
    }
  });
}
