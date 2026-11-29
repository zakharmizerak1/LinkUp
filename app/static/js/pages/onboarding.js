// Анкета (/welcome) для вже доступного функціоналу: інтереси → місто й категорії → акаунт.
// Гість: чернетка лише в sessionStorage і надсилається на сервер під час реєстрації.
// Авторизований: «Зберегти» оновлює профіль через PUT /api/me.
// Цілі, уподобання й фото з’являться після відповідних API (docs/design/UX_FLOWS.md, розділ 4).
import { h, icon, mount, announce } from '../core/dom.js';
import { getState, setState } from '../core/store.js';
import { me as meApi, auth as authApi } from '../api/endpoints.js';
import { getOnboardingDraft, saveOnboardingDraft, clearOnboardingDraft, saveCategoryPrefs, getCategoryPrefs, markSignedIn } from '../core/session.js';
import { navigate } from '../core/router.js';
import { chipGroup, checkedIds, field, validate, showServerError, formError, submitButton, withBusy } from '../components/form.js';
import { toast } from '../components/toast.js';
import { brandLogo } from '../components/layout.js';

const TOTAL = 3;

export function renderOnboarding(container) {
  const { me, interests, categories } = getState();
  const draft = me
    ? { interest_ids: me.interests.map((i) => i.id), city: me.city || '', category_ids: getCategoryPrefs(), ...getOnboardingDraft() }
    : getOnboardingDraft();
  let step = Math.min(Math.max(Number(draft.step) || 1, 1), TOTAL);

  const card = h('div', { class: 'welcome-card' });
  const progressFill = h('div', { class: 'progress-fill' });
  const progressText = h('p', { class: 'progress-label' });
  const progress = h('div', { class: 'progress' },
    progressText,
    h('div', { class: 'progress-track', role: 'progressbar', 'aria-label': 'Прогрес анкети', 'aria-valuemin': '1', 'aria-valuemax': String(TOTAL) }, progressFill));

  container.append(h('section', { class: 'welcome-shell' },
    h('div', { class: 'welcome-top' }, brandLogo(), me ? null : h('a', { class: 'btn btn-ghost', href: '/welcome?auth=login' }, 'У мене вже є акаунт')),
    h('div', { class: 'welcome-body' }, progress, card)));

  const persist = (patch) => { Object.assign(draft, patch); saveOnboardingDraft({ ...draft, step }); };

  const nav = ({ back = true, nextLabel = 'Далі', skip = false, submit } = {}) => h('div', { class: 'step-actions' },
    back && step > 1 ? h('button', { type: 'button', class: 'btn btn-secondary', on: { click: () => go(step - 1) } }, icon('arrow-left'), 'Назад') : h('span'),
    h('div', { class: 'step-actions-end' },
      skip ? h('button', { type: 'button', class: 'btn btn-ghost', on: { click: () => go(step + 1, true) } }, 'Пропустити') : null,
      submit || h('button', { type: 'submit', class: 'btn btn-primary' }, nextLabel, icon('arrow-right'))));

  function stepInterests() {
    const form = h('form', { class: 'stack step-panel', novalidate: true },
      h('h1', { id: 'step-title', tabindex: '-1' }, 'Що тобі цікаво?'),
      h('p', { class: 'muted' }, 'Обери кілька тем, так буде простіше знайти людей зі схожими інтересами. Змінити можна будь-коли.'),
      chipGroup({ legend: 'Інтереси', name: 'interests', items: interests, selected: draft.interest_ids || [] }),
      nav({ skip: true }));
    form.addEventListener('submit', (e) => { e.preventDefault(); persist({ interest_ids: checkedIds(form, 'interests') }); go(2); });
    return form;
  }

  function stepPlace() {
    const city = field({ label: 'Твоє місто', name: 'city', maxlength: 100, autocomplete: 'address-level2', value: draft.city || 'Львів', hint: 'Поки що LinkUp працює для Львова, але місто можна змінити.' });
    const form = h('form', { class: 'stack step-panel', novalidate: true },
      h('h1', { id: 'step-title', tabindex: '-1' }, 'Які плани показувати першими?'),
      h('p', { class: 'muted' }, 'Обрані категорії підніматимуться вище в каталозі. Це налаштування зберігається лише в цьому браузері.'),
      city.el,
      chipGroup({ legend: 'Категорії планів', name: 'categories', items: categories, selected: draft.category_ids || [] }),
      nav({ skip: true, nextLabel: me ? 'До підсумку' : 'До акаунта' }));
    form.addEventListener('submit', (e) => {
      e.preventDefault();
      if (!validate(form)) return;
      persist({ city: form.elements.city.value.trim(), category_ids: checkedIds(form, 'categories') });
      go(3);
    });
    return form;
  }

  function summaryList() {
    const names = (items, ids) => items.filter((i) => (ids || []).includes(i.id)).map((i) => i.name);
    const row = (label, values, back) => h('div', { class: 'summary-row' },
      h('dt', {}, label),
      h('dd', {}, values.length ? values.join(', ') : h('span', { class: 'muted' }, 'не обрано')),
      h('dd', {}, h('button', { type: 'button', class: 'btn btn-ghost btn-sm', on: { click: () => go(back) } }, 'Змінити')));
    return h('dl', { class: 'summary' },
      row('Інтереси', names(interests, draft.interest_ids), 1),
      row('Місто', draft.city ? [draft.city] : [], 2),
      row('Категорії', names(categories, draft.category_ids), 2));
  }

  function stepAccount() {
    if (me) {
      const submit = submitButton('Зберегти', { block: false });
      const errorBox = formError();
      const form = h('form', { class: 'stack step-panel', novalidate: true },
        h('h1', { id: 'step-title', tabindex: '-1' }, 'Перевір свої вподобання'), summaryList(), errorBox, nav({ submit }));
      form.addEventListener('submit', async (e) => {
        e.preventDefault();
        try {
          const updated = await withBusy(submit, () => meApi.update({ name: me.name, city: draft.city || '', bio: me.bio || '', interest_ids: draft.interest_ids || [] }));
          saveCategoryPrefs(draft.category_ids || []);
          clearOnboardingDraft();
          setState({ me: updated });
          toast('Вподобання збережено');
          navigate('/');
        } catch (error) { showServerError(form, error); }
      });
      return form;
    }
    const name = field({ label: 'Ім’я', name: 'name', required: true, minlength: 2, maxlength: 80, autocomplete: 'given-name' });
    const email = field({ label: 'Email', name: 'email', type: 'email', required: true, maxlength: 255, autocomplete: 'email', inputmode: 'email', spellcheck: 'false' });
    const password = field({ label: 'Пароль', name: 'password', type: 'password', required: true, minlength: 10, maxlength: 128, autocomplete: 'new-password', hint: 'Щонайменше 10 символів.' });
    const submit = submitButton('Створити акаунт');
    const errorBox = formError();
    const form = h('form', { class: 'stack step-panel', novalidate: true },
      h('h1', { id: 'step-title', tabindex: '-1' }, 'Останній крок: акаунт'),
      h('p', { class: 'muted' }, 'Акаунт потрібен, щоб подавати заявки й писати в чатах планів.'),
      summaryList(), name.el, email.el, password.el, errorBox, nav({ submit }));
    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      if (!validate(form)) return;
      try {
        const data = await withBusy(submit, () => authApi.register({
          name: form.elements.name.value.trim(), email: form.elements.email.value.trim(), password: form.elements.password.value,
          city: draft.city || '', interest_ids: draft.interest_ids || [],
        }));
        saveCategoryPrefs(draft.category_ids || []);
        clearOnboardingDraft();
        markSignedIn(true);
        setState({ me: data.user });
        toast('Акаунт створено. Ласкаво просимо!');
        navigate('/', { replace: true });
      } catch (error) { form.elements.password.value = ''; showServerError(form, error); }
    });
    return form;
  }

  function go(target, skipped = false) {
    const direction = target > step ? 'forward' : 'back';
    step = Math.min(Math.max(target, 1), TOTAL);
    saveOnboardingDraft({ ...draft, step });
    progressText.textContent = `Крок ${step} з ${TOTAL}`;
    progressFill.dataset.step = String(step);
    progress.querySelector('[role=progressbar]').setAttribute('aria-valuenow', String(step));
    const panel = step === 1 ? stepInterests() : step === 2 ? stepPlace() : stepAccount();
    panel.dataset.direction = direction;
    mount(card, panel);
    panel.querySelector('#step-title')?.focus({ preventScroll: true });
    announce(`Крок ${step} з ${TOTAL}${skipped ? ', попередній пропущено' : ''}`);
  }

  go(step);
}
