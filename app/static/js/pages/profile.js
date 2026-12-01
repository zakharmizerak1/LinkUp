// Профіль (/profile): ті самі секції, що й в анкеті, згруповані в розділи — основне, цілі й інтереси,
// уподобання, приватність — плюс безпека акаунта. Кожен розділ зберігає весь профіль одним запитом,
// бо запланований PUT /api/me/onboarding замінює профіль цілком (`save_profile`).
import { h, mount } from '../core/dom.js';
import { getState, setState } from '../core/store.js';
import { me as meApi, auth as authApi } from '../api/endpoints.js';
import { persistProfile, loadLookups } from '../api/profile.js';
import { clearSession } from '../core/session.js';
import { navigate } from '../core/router.js';
import { confirmDialog } from '../components/dialog.js';
import { initials } from '../core/format.js';
import { field, validate, showServerError, formError, submitButton, withBusy } from '../components/form.js';
import { buildSections } from '../components/profile-sections.js';
import { loading, errorState } from '../components/states.js';
import { toast, toastError } from '../components/toast.js';
import { signInGate } from './gate.js';
import { profileFromServer, hasExtendedProfile, validateStep, ageOn } from '../core/social-model.js';

const GROUPS = [
  { id: 'main', title: 'Основне', sections: ['about', 'profile'], steps: ['about', 'profile'] },
  { id: 'interests', title: 'Цілі та інтереси', sections: ['goals', 'interests'], steps: [] },
  { id: 'prefs', title: 'Уподобання', sections: ['company', 'schedule'], steps: ['company', 'schedule'] },
  { id: 'privacy', title: 'Приватність', sections: ['privacy'], steps: [] },
];

export const profilePage = {
  title: 'Мій профіль',
  render(container) {
    const { me } = getState();
    if (!me) { signInGate(container, 'Твій профіль', 'Увійди, щоб редагувати профіль.'); return; }
    const extended = hasExtendedProfile(me);
    const model = profileFromServer(me);
    const age = ageOn(model.birth_date);
    const body = h('div', { class: 'stack' });
    container.append(h('section', { class: 'page container-narrow', 'aria-labelledby': 'profile-title' },
      h('div', { class: 'page-head profile-head' },
        h('span', { class: 'avatar avatar-lg', 'aria-hidden': 'true' }, initials(me.name)),
        h('div', {}, h('h1', { id: 'profile-title' }, me.name),
          h('p', {}, age !== null ? `${age} р. · ` : '', 'Що бачать інші, налаштовується в розділі «Приватність». Email бачиш лише ти.'),
          h('a', { class: 'btn btn-ghost btn-sm', href: `/people?user=${me.id}` }, 'Як мене бачать інші'))),
      extended ? null : h('p', { class: 'alert alert-info', role: 'status' }, 'Розширений профіль ще підключається на сервері. Зараз зберігаються імʼя, місто, опис та інтереси; цілі, уподобання, дата народження й приватність — після підключення.'),
      model.onboarding_completed || !extended ? null : h('p', { class: 'alert alert-info' }, 'Анкету ще не завершено. ', h('a', { href: '/welcome' }, 'Пройти анкету')),
      body, securityPanel()));

    const sectionForm = (group, lookups) => {
      const sections = buildSections(group.sections, model, lookups);
      const submit = submitButton(`Зберегти: ${group.title.toLowerCase()}`, { variant: 'secondary' });
      const form = h('form', { class: 'stack panel', novalidate: true, 'aria-labelledby': `pf-${group.id}` },
        h('h2', { id: `pf-${group.id}`, class: 'h3' }, group.title), sections.nodes, formError(), h('div', {}, submit));
      form.addEventListener('submit', async (e) => {
        e.preventDefault();
        sections.read();
        const errors = Object.assign({}, ...group.steps.map((s) => validateStep(s, model)));
        if (!extended) delete errors.birth_date; // до підключення дату народження нікуди зберегти
        if (Object.keys(errors).length) { showServerError(form, { fields: errors, message: 'Перевір виділені поля.' }); return; }
        try {
          const { full } = await withBusy(submit, () => persistProfile(model));
          container.querySelector('#profile-title').textContent = model.name;
          toast(full ? 'Профіль оновлено' : 'Збережено імʼя, місто, опис та інтереси');
        } catch (error) { showServerError(form, error); }
      });
      return form;
    };

    const load = () => {
      loading(body, 'Завантажуємо профіль', 2);
      loadLookups()
        .then((lookups) => mount(body, GROUPS.map((g) => sectionForm(g, lookups))))
        .catch((error) => mount(body, errorState(error, load)));
    };
    load();
  },
};

/** Безпека акаунта: зміна пароля (відкликає інші сесії) і вихід з усіх пристроїв. */
function securityPanel() {
  const current = field({ label: 'Поточний пароль', name: 'current_password', type: 'password', required: true, maxlength: 128, autocomplete: 'current-password' });
  const next = field({ label: 'Новий пароль', name: 'new_password', type: 'password', required: true, minlength: 10, maxlength: 128, autocomplete: 'new-password', hint: 'Щонайменше 10 символів. Після зміни на інших пристроях доведеться увійти знову.' });
  const submit = submitButton('Змінити пароль', { variant: 'secondary' });
  // Прихований username допомагає менеджерам паролів зберегти новий пароль для правильного акаунта.
  const username = h('input', { type: 'email', name: 'username', autocomplete: 'username', value: getState().me?.email || '', hidden: true, readonly: true, tabindex: '-1', 'aria-hidden': 'true' });
  const form = h('form', { class: 'stack', novalidate: true }, username, current.el, next.el, formError(), h('div', {}, submit));
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!validate(form)) return;
    try {
      await withBusy(submit, () => meApi.changePassword({ current_password: form.elements.current_password.value, new_password: form.elements.new_password.value }));
      form.reset();
      toast('Пароль змінено. Інші пристрої вийшли з акаунта.');
    } catch (error) { showServerError(form, error); }
  });

  const everywhere = h('button', { type: 'button', class: 'btn btn-ghost' }, 'Вийти на всіх пристроях');
  everywhere.addEventListener('click', async () => {
    const ok = await confirmDialog({ title: 'Вийти на всіх пристроях?', message: 'Усі сесії, зокрема ця, завершаться. Щоб продовжити, увійди знову.', confirmLabel: 'Вийти всюди', danger: true });
    if (!ok) return;
    try {
      await withBusy(everywhere, () => authApi.logoutAll());
      clearSession();
      setState({ me: null });
      navigate('/');
      toast('Усі сесії завершено');
    } catch (error) { toastError(error.message); }
  });

  return h('section', { class: 'stack panel', 'aria-labelledby': 'security-title' },
    h('h2', { id: 'security-title', class: 'h3' }, 'Безпека акаунта'),
    form,
    h('div', { class: 'stack' }, h('p', { class: 'muted small' }, 'Загубив телефон чи входив з чужого комп’ютера? Заверши всі сесії одразу.'), h('div', {}, everywhere)));
}
