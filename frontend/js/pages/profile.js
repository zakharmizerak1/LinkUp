// Мій профіль: дані, інтереси, аватар і зміна пароля.
// Email і дата народження видно лише тут; іншим людям сервер показує тільки вік.
import { h, icon, mount } from '../core/dom.js';
import { getState, setState } from '../core/store.js';
import { api, setCsrfToken } from '../api.js';
import { field, validate, showServerError, formError, submitButton, withBusy, chipGroup, checkedIds } from '../components/form.js';
import { avatar } from '../components/avatar.js';
import { loading, doneLoading, errorState } from '../components/states.js';
import { toast, toastError } from '../components/toast.js';
import { requireUser } from './gate.js';
import { passwordField } from './auth.js';

const AVATAR_TYPES = ['image/jpeg', 'image/png', 'image/webp'];

function avatarSection(me, onChange) {
  const input = h('input', { type: 'file', id: 'avatar-file', accept: AVATAR_TYPES.join(','), class: 'visually-hidden' });
  const remove = h('button', { type: 'button', class: 'btn btn-ghost btn-sm', hidden: !me.has_avatar }, 'Видалити фото');
  const save = async (request) => {
    try { onChange(await request()); } catch (error) { toastError(error.message); }
  };
  input.addEventListener('change', () => {
    const file = input.files[0];
    input.value = '';
    if (!file) return;
    if (!AVATAR_TYPES.includes(file.type)) { toastError('Підтримуються лише JPEG, PNG і WebP.'); return; }
    if (file.size > 5 * 1024 * 1024) { toastError('Файл більший за 5 МБ.'); return; }
    save(() => api('/me/avatar', { method: 'POST', body: file }));
  });
  remove.addEventListener('click', () => save(() => api('/me/avatar', { method: 'DELETE' })));
  return h('div', { class: 'page-head profile-head' }, avatar(me, 'xl'),
    h('div', { class: 'stack-xs' },
      h('h1', { id: 'profile-title' }, me.name),
      h('p', { class: 'muted' }, `${me.email} · ${me.age} р.`),
      h('div', { class: 'action-row' },
        h('label', { class: 'btn btn-secondary btn-sm', for: 'avatar-file' }, icon('camera', 'icon icon-sm'), 'Змінити фото'), input, remove),
      h('p', { class: 'field-hint' }, 'JPEG, PNG або WebP до 5 МБ. Метадані (зокрема геолокацію) видаляємо.')));
}

function profileForm(me, onSaved) {
  const { districts, interests } = getState();
  const fields = [
    field({ label: 'Ім’я', name: 'name', required: true, minlength: 2, maxlength: 60, value: me.name }),
    field({ label: 'Дата народження', name: 'birth_date', type: 'date', required: true, value: me.birth_date, hint: 'Іншим показуємо лише вік.' }),
    field({ label: 'Район Львова', name: 'district_id', type: 'select', optional: true, value: me.district_id,
      options: [{ value: '', label: 'Не вказувати' }, ...districts.map((d) => ({ value: d.id, label: d.name }))] }),
    field({ label: 'Про себе', name: 'bio', type: 'textarea', optional: true, maxlength: 500, rows: 3, value: me.bio }),
  ];
  const errorBox = formError();
  const submit = submitButton('Зберегти профіль');
  const form = h('form', { class: 'stack profile-form', novalidate: true, 'aria-labelledby': 'about-title' },
    h('h2', { id: 'about-title', class: 'h3' }, 'Про мене'),
    fields.map((f) => f.el),
    chipGroup({ legend: 'Інтереси', name: 'interest_ids', items: interests, selected: me.interest_ids, hint: 'За ними рахуємо збіг з іншими людьми. До 20.' }),
    errorBox, submit);
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!validate(form)) return;
    const value = (name) => form.elements[name].value.trim();
    const body = {
      name: value('name'), birth_date: value('birth_date'), bio: value('bio'),
      district_id: value('district_id') ? Number(value('district_id')) : null,
      interest_ids: checkedIds(form, 'interest_ids'),
    };
    try {
      onSaved(await withBusy(submit, () => api('/me', { method: 'PUT', body })));
      toast('Профіль збережено');
    } catch (error) {
      showServerError(form, error);
    }
  });
  return form;
}

function passwordForm() {
  const current = passwordField({ name: 'current_password', label: 'Поточний пароль', autocomplete: 'current-password' });
  const next = passwordField({ name: 'new_password', label: 'Новий пароль', minlength: 8, autocomplete: 'new-password', hint: 'Щонайменше 8 символів. Інші пристрої вийдуть з акаунта.' });
  const errorBox = formError();
  const submit = submitButton('Змінити пароль', { variant: 'secondary' });
  const form = h('form', { class: 'stack', novalidate: true, 'aria-labelledby': 'password-title' },
    h('h2', { id: 'password-title', class: 'h3' }, 'Пароль'), current.el, next.el, errorBox, submit);
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!validate(form)) return;
    try {
      await withBusy(submit, () => api('/me/password', { method: 'PUT', body: { current_password: current.input.value, new_password: next.input.value } }));
      // Сервер завершив усі сесії й відкрив нову — беремо її CSRF-токен.
      setCsrfToken((await api('/auth/session')).csrf_token);
      form.reset();
      toast('Пароль змінено');
    } catch (error) {
      showServerError(form, error);
    }
  });
  return form;
}

export const profilePage = {
  title: 'Мій профіль',
  render(container) {
    if (!requireUser(container, 'Мій профіль')) return;
    const root = h('section', { class: 'page container-narrow stack', 'aria-labelledby': 'profile-title' });
    container.append(root);
    const draw = (me) => {
      setState({ me });
      mount(root, avatarSection(me, draw), profileForm(me, draw), passwordForm(),
        h('p', {}, h('a', { href: `/people/${me.id}` }, 'Як мій профіль бачать інші')));
    };
    const load = async () => {
      loading(root, 'Завантажуємо профіль', 1);
      try {
        const me = await api('/me');
        doneLoading(root);
        draw(me);
      } catch (error) {
        doneLoading(root);
        mount(root, errorState(error, load));
      }
    };
    load();
  },
};
