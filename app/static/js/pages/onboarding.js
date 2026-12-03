// Семикрокова анкета (/welcome, FR-007/FR-008): про тебе → цілі → інтереси → компанія → час і місце →
// профіль і приватність → акаунт (лише для гостя). Авторизований користувач проходить кроки 1–6 і зберігає.
// Чернетка гостя в sessionStorage містить лише вибори з довідників і номер кроку; імʼя, дата народження,
// стать, опис і місто живуть тільки в памʼяті сторінки й не записуються в браузер.
// Завершення — PUT /api/me/onboarding (повний `ProfileUpdate`, обовʼязкова дата народження).
import { h, icon, mount, announce } from '../core/dom.js';
import { getState, setState } from '../core/store.js';
import { auth as authApi } from '../api/endpoints.js';
import { persistProfile, loadLookups } from '../api/profile.js';
import { getOnboardingDraft, saveOnboardingDraft, clearOnboardingDraft, saveCategoryPrefs, markSignedIn } from '../core/session.js';
import { navigate } from '../core/router.js';
import { field, validate, showServerError, formError, submitButton, withBusy } from '../components/form.js';
import { buildSections } from '../components/profile-sections.js';
import { loading, errorState } from '../components/states.js';
import { toast, toastError } from '../components/toast.js';
import { brandLogo } from '../components/layout.js';
import { checkMailPanel } from './auth.js';
import { STEPS, emptyProfile, profileFromServer, validateStep, GENDERS, FORMATS } from '../core/social-model.js';
import { photoManager } from '../components/photos.js';

/** Кроки → секції форми й тексти. */
const STEP_CONTENT = {
  about: { sections: ['about'], lead: 'Почнімо зі знайомства. Дата народження потрібна, щоб показувати вік, а не саму дату.' },
  goals: { sections: ['goals'], lead: 'Підкажи, чого очікуєш: друзів, компанію для хобі чи нові місця.', optional: true },
  interests: { sections: ['interests'], lead: 'Обери теми й плани, які тобі до душі. Змінити можна будь-коли.', optional: true },
  company: { sections: ['company'], lead: 'З ким тобі комфортно? Порожні поля означають «будь-хто».', optional: true },
  schedule: { sections: ['schedule'], lead: 'Коли зазвичай вільний(-а), скільки готовий(-а) витратити й де зручно зустрічатись.', optional: true },
  profile: { sections: ['profile', 'privacy'], lead: 'Як тебе бачитимуть інші. Усе приватне вимкнено, доки ти не ввімкнеш.' },
  account: { sections: [], lead: 'Акаунт потрібен, щоб подавати заявки, додавати друзів і писати в чатах.' },
};
const DRAFT_KEYS = ['interest_ids', 'goal_ids', 'preferred_category_ids', 'preferences'];

export function renderOnboarding(container) {
  const { me } = getState();
  const steps = me ? STEPS.filter((s) => s.id !== 'account') : STEPS;
  const total = steps.length;
  const draft = getOnboardingDraft();
  const model = me ? profileFromServer(me) : emptyProfile();
  // Чернетка гостя переживає підтвердження email: після першого входу незавершена анкета підхоплює відповіді.
  if (!me || !me.onboarding_completed) for (const key of DRAFT_KEYS) if (draft[key] !== undefined) model[key] = key === 'preferences' ? { ...model.preferences, ...draft[key] } : draft[key];
  let index = Math.min(Math.max(Number(draft.step) || 1, 1), total) - 1;

  const card = h('div', { class: 'welcome-card' });
  const progressFill = h('div', { class: 'progress-fill' });
  const progressText = h('p', { class: 'progress-label' });
  const bar = h('div', { class: 'progress-track', role: 'progressbar', 'aria-label': 'Прогрес анкети', 'aria-valuemin': '1', 'aria-valuemax': String(total) }, progressFill);
  container.append(h('section', { class: 'welcome-shell' },
    h('div', { class: 'welcome-top' }, brandLogo(), me ? h('a', { class: 'btn btn-ghost', href: '/profile' }, 'До профілю') : h('a', { class: 'btn btn-ghost', href: '/welcome?auth=login' }, 'У мене вже є акаунт')),
    h('div', { class: 'welcome-body' }, h('div', { class: 'progress' }, progressText, bar), card)));

  const saveDraft = () => {
    if (me) return;
    saveOnboardingDraft({ step: index + 1, ...Object.fromEntries(DRAFT_KEYS.map((k) => [k, model[k]])) });
  };

  let lookups = null;
  const nav = (step, submit) => h('div', { class: 'step-actions' },
    index > 0 ? h('button', { type: 'button', class: 'btn btn-secondary', on: { click: () => go(index - 1) } }, icon('arrow-left'), 'Назад') : h('span'),
    h('div', { class: 'step-actions-end' },
      STEP_CONTENT[step.id].optional ? h('button', { type: 'button', class: 'btn btn-ghost', on: { click: () => go(index + 1, true) } }, 'Пропустити') : null,
      submit || h('button', { type: 'submit', class: 'btn btn-primary' }, 'Далі', icon('arrow-right'))));

  function summary() {
    const pick = (items, ids) => (items || []).filter((i) => ids.includes(i.id)).map((i) => i.name);
    const label = (list, value) => list.find((o) => o.value === value)?.label;
    const p = model.preferences;
    const range = (a, b, unit = '') => (a || b ? `${a ?? '…'}–${b ?? '…'}${unit}` : '');
    const rows = [
      ['Про тебе', [model.name, model.birth_date ? `народження ${model.birth_date.split('-').reverse().join('.')}` : '', label(GENDERS, model.gender)].filter(Boolean), 0],
      ['Цілі', pick(lookups.goals, model.goal_ids), 1],
      ['Інтереси', pick(lookups.interests, model.interest_ids), 2],
      ['Категорії', pick(lookups.categories, model.preferred_category_ids), 2],
      ['Компанія', [range(p.age_min, p.age_max, ' років'), range(p.group_min, p.group_max, ' осіб')].filter(Boolean), 3],
      ['Час і місце', [p.time_from && p.time_to ? `${p.time_from.slice(0, 5)}–${p.time_to.slice(0, 5)}` : '', p.budget_max ? `до ${p.budget_max} грн` : '', label(FORMATS, p.activity_format), lookups.districts.find((d) => d.id === p.district_id)?.name].filter(Boolean), 4],
    ];
    return h('dl', { class: 'summary' }, rows.map(([title, values, target]) => h('div', { class: 'summary-row' },
      h('dt', {}, title),
      h('dd', {}, values.length ? values.join(', ') : h('span', { class: 'muted' }, 'не вказано')),
      h('dd', {}, h('button', { type: 'button', class: 'btn btn-ghost btn-sm', on: { click: () => go(target) } }, 'Змінити', h('span', { class: 'visually-hidden' }, `: ${title}`))))));
  }

  async function finishSignedIn(form, submit) {
    try {
      await withBusy(submit, () => persistProfile(model, { complete: true }));
      saveCategoryPrefs(model.preferred_category_ids);
      clearOnboardingDraft();
      toast('Анкету збережено');
      navigate('/profile');
    } catch (error) { showServerError(form, error); }
  }

  async function finishGuest(form, submit) {
    if (!validate(form)) return;
    let created = false;
    try {
      await withBusy(submit, async () => {
        const data = await authApi.register({
          name: model.name, email: form.elements.email.value.trim(), password: form.elements.password.value,
          city: model.city || '', interest_ids: model.interest_ids,
        });
        created = true;
        if (!data?.user) return; // ADR-010: сесії ще немає, спершу підтвердження email
        markSignedIn(true);
        setState({ me: data.user });
        await persistProfile(model, { complete: true });
        toast('Акаунт створено, анкету збережено');
      });
      saveCategoryPrefs(model.preferred_category_ids);
      if (!getState().me) {
        // Сервер відповідає однаково для нової й наявної адреси (SEC-007). Чернетку лишаємо до першого входу.
        saveOnboardingDraft({ step: 1, ...Object.fromEntries(DRAFT_KEYS.map((k) => [k, model[k]])) });
        mount(card, checkMailPanel(form.elements.email.value.trim()));
        card.querySelector('h2')?.focus();
        return;
      }
      clearOnboardingDraft();
      navigate('/', { replace: true });
    } catch (error) {
      form.elements.password.value = '';
      if (!created) { showServerError(form, error); return; }
      // Акаунт уже є, а анкету сервер відхилив: продовжуємо в профілі, де видно поле з помилкою.
      clearOnboardingDraft();
      toastError(`Акаунт створено, але анкету не збережено: ${error.message}`);
      navigate('/profile', { replace: true });
    }
  }

  function render(step) {
    const content = STEP_CONTENT[step.id];
    const sections = buildSections(content.sections, model, lookups);
    const errorBox = formError();
    const last = index === total - 1;
    let extra = [];
    let submit = null;
    if (step.id === 'account') {
      const email = field({ label: 'Email', name: 'email', type: 'email', required: true, maxlength: 255, autocomplete: 'email', inputmode: 'email', spellcheck: 'false' });
      const password = field({ label: 'Пароль', name: 'password', type: 'password', required: true, minlength: 10, maxlength: 128, autocomplete: 'new-password', hint: 'Щонайменше 10 символів.' });
      extra = [summary(), email.el, password.el];
      submit = submitButton('Створити акаунт');
    } else if (last) {
      extra = [h('h2', { class: 'h3' }, 'Перевір відповіді'), summary()];
    }
    if (step.id === 'profile') {
      // FR-014: аватар можна додати вже в анкеті; гостю — після створення акаунта (потрібен вхід).
      extra.unshift(me ? photoManager({ name: model.name || me.name, avatarOnly: true })
        : h('p', { class: 'muted small' }, 'Аватар і фото можна буде додати в профілі одразу після реєстрації.'));
      submit = submitButton('Зберегти анкету');
    }
    const form = h('form', { class: 'stack step-panel', novalidate: true },
      h('h1', { id: 'step-title', tabindex: '-1' }, step.title),
      h('p', { class: 'muted' }, content.lead),
      sections.nodes, ...extra, errorBox, nav(step, submit));
    form.addEventListener('submit', (e) => {
      e.preventDefault();
      sections.read();
      const errors = validateStep(step.id, model);
      if (Object.keys(errors).length) { showServerError(form, { fields: errors, message: 'Перевір виділені поля.' }); return; }
      if (step.id === 'account') { finishGuest(form, submit); return; }
      if (last) { finishSignedIn(form, submit); return; }
      go(index + 1);
    });
    // «Назад», «Пропустити» й «Змінити» теж зберігають уже введене на цьому кроці.
    form.addEventListener('click', (e) => { if (e.target.closest('button[type=button]')) sections.read(); }, true);
    return form;
  }

  function go(target, skipped = false) {
    const direction = target > index ? 'forward' : 'back';
    index = Math.min(Math.max(target, 0), total - 1);
    saveDraft();
    const step = steps[index];
    progressText.textContent = `Крок ${index + 1} з ${total}: ${step.title}`;
    progressFill.style.transform = `scaleX(${(index + 1) / total})`;
    bar.setAttribute('aria-valuenow', String(index + 1));
    const panel = render(step);
    panel.dataset.direction = direction;
    mount(card, panel);
    panel.querySelector('#step-title')?.focus({ preventScroll: true });
    announce(`Крок ${index + 1} з ${total}${skipped ? ', попередній пропущено' : ''}`);
  }

  const start = () => {
    loading(card, 'Готуємо анкету', 1);
    loadLookups()
      .then((data) => { lookups = data; go(index); })
      .catch((error) => mount(card, errorState(error, start)));
  };
  start();
}
