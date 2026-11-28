// Редагування профілю (/profile). Інтереси — чипи замість <select multiple> з Ctrl-кліком.
import { h } from '../core/dom.js';
import { getState, setState } from '../core/store.js';
import { me as meApi } from '../api/endpoints.js';
import { initials } from '../core/format.js';
import { field, validate, showServerError, formError, submitButton, withBusy, chipGroup, checkedIds } from '../components/form.js';
import { toast } from '../components/toast.js';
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
      form));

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
