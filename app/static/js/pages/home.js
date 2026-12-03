// Головна: Landing для гостя, Home для авторизованого. Лише справжні дані з API — без вигаданих людей і подій.
import { readPage } from '../api/pagination.js';
import { h, icon, mount } from '../core/dom.js';
import { getState } from '../core/store.js';
import { activities as activitiesApi, my, feed } from '../api/endpoints.js';
import { activityCard, activityHref, sortAvailableFirst } from '../components/activity-card.js';
import { loading, doneLoading, emptyState, errorState } from '../components/states.js';
import { createPlanButton } from '../components/activity-form.js';
import { getCategoryPrefs } from '../core/session.js';
import { count, parseApiDate, formatTime, formatDate } from '../core/format.js';
import { districtLine } from '../components/district-line.js';
import { isAborted } from '../api/client.js';
import { navigate } from '../core/router.js';

export function photo(name, alt, { eager = false, sizes = '(min-width: 1024px) 50vw, 100vw', width = 1280, height = 853 } = {}) {
  return h('img', {
    src: `/static/img/photos/${name}-1280.webp`,
    srcset: `/static/img/photos/${name}-640.webp 640w, /static/img/photos/${name}-1280.webp 1280w`,
    sizes, alt, width, height,
    loading: eager ? 'eager' : 'lazy',
    decoding: 'async',
    fetchpriority: eager ? 'high' : null,
  });
}

async function upcoming(container, { limit = 6, title = 'Найближчі плани' } = {}) {
  const list = h('div');
  container.append(h('section', { class: 'section', 'aria-labelledby': 'upcoming-title' },
    h('div', { class: 'container' },
      h('div', { class: 'section-head' },
        h('h2', { id: 'upcoming-title', class: 'board-title' }, title),
        h('a', { class: 'btn btn-secondary', href: '/explore' }, 'Усі плани', icon('arrow-right'))),
      list)));
  const load = async () => {
    loading(list, 'Завантажуємо найближчі плани', 3);
    try {
      const items = sortAvailableFirst(await activitiesApi.list(new URLSearchParams(), 'home-upcoming'), getCategoryPrefs()).slice(0, limit);
      doneLoading(list);
      mount(list, items.length
        ? h('div', { class: 'card-grid' }, items.map((a) => activityCard(a)))
        : emptyState({
          iconName: 'calendar', title: 'Поки що планів немає', text: 'Стань першою людиною, яка запропонує зустріч.',
          action: getState().me ? createPlanButton((a) => navigate(activityHref(a.id))) : h('a', { class: 'btn btn-primary', href: '/welcome' }, 'Створити акаунт'),
        }));
    } catch (error) {
      if (isAborted(error)) return;
      doneLoading(list);
      mount(list, errorState(error, load));
    }
  };
  await load();
}

function howItWorks() {
  const step = (n, title, text) => h('li', { class: 'how-step' }, h('span', { class: 'how-num', 'aria-hidden': 'true' }, n), h('h3', {}, title), h('p', { class: 'muted' }, text));
  return h('section', { class: 'how-band', 'aria-labelledby': 'how-title' },
    photo('park', 'Осінні доріжки Стрийського парку у Львові', { sizes: '100vw' }),
    h('div', { class: 'container how-band-inner' },
      h('h2', { id: 'how-title' }, 'Від ідеї до зустрічі'),
      h('ol', { class: 'how-steps', role: 'list' },
        step('01', 'Знайди або запропонуй план', 'Фільтруй за датою, категорією, районом або створи свій за хвилину.'),
        step('02', 'Подай заявку', 'Організатор бачить твоє коротке повідомлення й вирішує, кого прийняти.'),
        step('03', 'Домовтеся в чаті', 'Після підтвердження відкривається спільний чат і точна точка зустрічі.'))));
}

/** Смуга «Обери лінію»: шість районів Львова як лінії маршрутів; кожна веде до планів району. */
function linesBand() {
  const list = getState().districts || [];
  if (!list.length) return null;
  return h('section', { class: 'lines-band', 'aria-labelledby': 'lines-title' },
    h('div', { class: 'container lines-inner' },
      h('h2', { id: 'lines-title', class: 'lines-title' }, 'Обери лінію'),
      h('ul', { class: 'lines-list', role: 'list' }, list.map((d) => h('li', {},
        h('a', { href: `/explore?district_id=${encodeURIComponent(d.id)}` }, districtLine(d.id, { size: 'lg' }), h('span', {}, d.name)))))));
}

/** Пошук у жовтій смузі веде до каталогу з параметром q (той самий, що й у фільтрах каталогу). */
function bandSearch() {
  const input = h('input', { class: 'band-search-input', type: 'search', id: 'band-q', name: 'q', maxlength: 100, placeholder: 'Настолки, біг, кіно…', autocomplete: 'off', enterkeyhint: 'search' });
  return h('form', { class: 'band-search', role: 'search', action: '/explore', on: { submit: (e) => { e.preventDefault(); const q = input.value.trim(); navigate(q ? `/explore?q=${encodeURIComponent(q)}` : '/explore'); } } },
    h('label', { class: 'visually-hidden', for: 'band-q' }, 'Що шукаєш'), input,
    h('button', { type: 'submit', class: 'band-search-go', 'aria-label': 'Знайти' }, icon('arrow-right')));
}

/** Табличка «Найближчий план» у жовтій смузі. Порожня, поки немає даних, — без вигаданого змісту. */
function nextPlanSlot() {
  const slot = h('div', { class: 'next-slot' });
  activitiesApi.list(new URLSearchParams({ limit: '6', offset: '0' }), 'home-next').then((data) => {
    const items = sortAvailableFirst(readPage(data).items);
    const a = items.find((x) => x.spots_left > 0) || items[0];
    if (!a) return;
    mount(slot, h('a', { class: 'next-plan', href: activityHref(a.id) },
      h('span', { class: 'next-k' }, 'Найближчий план'),
      h('time', { class: 'next-t', datetime: a.starts_at }, formatTime(a.starts_at)),
      h('span', { class: 'next-n' }, a.title),
      h('span', { class: 'next-m' }, districtLine(a.district_id), formatDate(a.starts_at))));
  }).catch(() => {});
  return slot;
}

export function safetyTips() {
  const tip = (iconName, title, text) => h('li', { class: 'tip' }, icon(iconName), h('div', {}, h('h3', {}, title), h('p', { class: 'muted' }, text)));
  return h('section', { class: 'section', 'aria-labelledby': 'safety-title' },
    h('div', { class: 'container' },
      h('div', { class: 'section-head' }, h('h2', { id: 'safety-title', class: 'board-title' }, 'Зустрічайся спокійно')),
      h('ul', { class: 'tips', role: 'list' },
        tip('map-pin', 'Обирай публічні місця', 'Кав’ярня, парк, клуб чи площа, а не чиясь квартира.'),
        tip('lock', 'Не вказуй домашню адресу', 'Місце зустрічі в плані: заклад чи орієнтир, а не адреса проживання.'),
        tip('message-circle', 'Домовляйся в чаті плану', 'Особисті контакти можна дати пізніше, коли ти вже знайомий(-а) з людьми.'))));
}

function landing(container) {
  container.append(h('section', { class: 'signal-band hero', 'aria-labelledby': 'hero-title' },
    h('div', { class: 'container hero-grid' },
      h('div', { class: 'hero-copy' },
        h('h1', { id: 'hero-title', class: 'display' }, 'Куди йдемо сьогодні?'),
        h('p', { class: 'hero-lead' }, 'Компанія для прогулянок, настолок, кіно й пробіжок у Львові. Створи план або приєднайся до чужого — організатор сам вирішує, кого прийняти.'),
        bandSearch(),
        h('div', { class: 'hero-actions' },
          h('a', { class: 'btn btn-primary', href: '/welcome' }, 'Створити акаунт', icon('arrow-right')),
          h('a', { class: 'btn btn-secondary', href: '/explore' }, 'Переглянути плани'))),
      nextPlanSlot())));
  container.append(...[linesBand()].filter(Boolean));
  upcoming(container, { title: 'Відправлення' });
  container.append(howItWorks(), safetyTips());
}

async function home(container) {
  const { me } = getState();
  const mine = h('div');
  const first = (me.name || '').split(/\s+/)[0];
  container.append(h('section', { class: 'signal-band hero hero-user', 'aria-labelledby': 'home-title' },
    h('div', { class: 'container hero-grid' },
      h('div', { class: 'hero-copy' },
        h('h1', { id: 'home-title', class: 'display' }, first ? `Куди йдемо, ${first}?` : 'Куди йдемо?'),
        bandSearch(),
        h('div', { class: 'hero-actions' }, createPlanButton((a) => navigate(activityHref(a.id))))),
      nextPlanSlot())));
  container.append(h('section', { class: 'section container', 'aria-labelledby': 'mine-title' },
    h('div', { class: 'section-head' }, h('h2', { id: 'mine-title', class: 'board-title' }, 'Твої найближчі'), h('a', { class: 'btn btn-secondary', href: '/my-activities' }, 'Мої плани', icon('arrow-right'))),
    mine));

  const load = async () => {
    loading(mine, 'Завантажуємо твої плани', 2);
    try {
      // Обмежені сторінки замість повних списків: для головної вистачає найближчих 50.
      const first50 = new URLSearchParams({ limit: '50', offset: '0' });
      const [hosted, requests] = (await Promise.all([my.activities(first50), my.requests(first50)])).map((d) => readPage(d).items);
      doneLoading(mine);
      const now = Date.now();
      const isUpcoming = (a) => (a.status ?? 'open') === 'open' && (parseApiDate(a.starts_at)?.getTime() ?? 0) > now;
      const pendingCount = hosted.filter(isUpcoming).reduce((sum, a) => sum + (a.requests || []).filter((r) => r.status === 'pending').length, 0);
      const joined = requests.filter((r) => r.status === 'accepted').map((r) => r.activity);
      const items = [...hosted, ...joined].filter(isUpcoming)
        .sort((a, b) => parseApiDate(a.starts_at) - parseApiDate(b.starts_at)).slice(0, 6);
      mount(mine,
        pendingCount ? h('div', { class: 'alert alert-warning home-alert', role: 'status' }, icon('bell'),
          h('div', {}, h('strong', {}, `${count(pendingCount, ['заявка чекає', 'заявки чекають', 'заявок чекають'])} на твоє рішення`),
            h('a', { href: '/my-activities' }, 'Переглянути заявки'))) : null,
        items.length
          ? h('div', { class: 'card-grid' }, items.map((a) => activityCard(a, { headingLevel: 'h2' })))
          : emptyState({ iconName: 'calendar', title: 'Найближчих планів поки немає', text: 'Приєднайся до чужого плану або запропонуй свій.', action: h('a', { class: 'btn btn-primary', href: '/explore' }, 'Знайти план') }));
    } catch (error) {
      if (isAborted(error)) return;
      doneLoading(mine);
      mount(mine, errorState(error, load));
    }
  };
  await load();
  container.append(feedSection(), ...[linesBand()].filter(Boolean));
  upcoming(container, { title: 'Відправлення' });
}

/** «Для тебе» (FR-026): плани з улюблених категорій і від організаторів зі спільними інтересами. */
function feedSection() {
  const body = h('div', {});
  const section = h('section', { class: 'section container', 'aria-labelledby': 'feed-title' },
    h('div', { class: 'section-head' }, h('div', {}, h('h2', { id: 'feed-title', class: 'board-title' }, 'Для тебе'),
      h('p', { class: 'muted small' }, 'За твоїми улюбленими категоріями та інтересами. Налаштувати — у профілі.'))), body);
  const load = async () => {
    loading(body, 'Підбираємо плани', 3);
    try {
      const page = readPage(await feed(new URLSearchParams({ limit: '6', offset: '0' })));
      doneLoading(body);
      mount(body, page.items.length
        ? h('div', { class: 'card-grid' }, page.items.map((a) => activityCard(a, { headingLevel: 'h3' })))
        : emptyState({ iconName: 'sparkles', title: 'Поки нічого підібрати', text: 'Додай улюблені категорії та інтереси в профілі.', action: h('a', { class: 'btn btn-secondary', href: '/profile' }, 'До профілю'), headingLevel: 'h3' }));
    } catch (error) { doneLoading(body); mount(body, errorState(error, load, { headingLevel: 'h3' })); }
  };
  load();
  return section;
}

export const homePage = {
  title: () => (getState().me ? 'Головна' : 'Компанія для спільних планів у Львові'),
  render(container) {
    if (getState().me) home(container); else landing(container);
  },
};
