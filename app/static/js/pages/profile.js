// Редагування профілю (/profile). Інтереси — чипи замість <select multiple> з Ctrl-кліком.
import { h } from '../core/dom.js';
import { getState, setState } from '../core/store.js';
import { me as meApi, auth as authApi } from '../api/endpoints.js';
import { clearSession } from '../core/session.js';
import { navigate } from '../core/router.js';
import { confirmDialog } from '../components/dialog.js';
import { initials } from '../core/format.js';
import { field, validate, showServerError, formError, submitButton, withBusy, chipGroup, checkedIds } from '../components/form.js';
import { toast, toastError } from '../components/toast.js';
import { signInGate } from './gate.js';

export const profilePage = {
  title: 'Мій профіль',
  render(container) {
    const { me, interests } = getState();
    if (!me) { signInGate(container, 'Твій профіль', 'Увійди, щоб редагувати профіль.'); return; }
    const name = field({ label: 'Ім’я', name: 'name', required: true, minlength: 2, maxlength: 80, autocomplete: 'given-name', value: me.name });
    const email = field({ label: 'Email', name: 'email_display', type: 'email', disabled: true, value: me.email, hint: 'Email бачиш лише ти. Змінити його можна буде після появи захищеної зміни email.' });
    const city = field({ label: 'Місто', name: 'city', optional: true, maxlength: 100, autocomplete: 'address-level2', value: me.city });
    const bio = field({ label: 'Про себе', name: 'bio', type: 'textarea', optional: true, maxlength: 1000, rows: 4, value: me.bio, hint: 'Кілька слів про те, що любиш робити. Не пиши тут телефон чи адресу.' });
    const submit = submitButton('Зберегти профіль');
    const errorBox = formError();
    const form = h('form', { class: 'stack panel profile-form', novalidate: true },
      name.el, email.el, city.el, bio.el,
      chipGroup({ legend: 'Інтереси', name: 'interests', items: interests, selected: me.interests.map((i) => i.id) }),
      errorBox, h('div', {}, submit));

    container.append(h('section', { class: 'page container-narrow', 'aria-labelledby': 'profile-title' },
      h('div', { class: 'page-head profile-head' },
        h('span', { class: 'avatar avatar-lg', 'aria-hidden': 'true' }, initials(me.name)),
        h('div', {}, h('h1', { id: 'profile-title' }, me.name),
          h('p', {}, 'Інші користувачі бачать твоє ім’я, місто, опис та інтереси, але не email.'))),
      form, securityPanel()));

    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      if (!validate(form)) return;
      try {
        const updated = await withBusy(submit, () => meApi.update({
          name: form.elements.name.value.trim(), city: form.elements.city.value.trim(), bio: form.elements.bio.value.trim(),
          interest_ids: checkedIds(form, 'interests'),
        }));
        setState({ me: updated });
        container.querySelector('#profile-title').textContent = updated.name;
        toast('Профіль оновлено');
      } catch (error) { showServerError(form, error); }
    });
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
