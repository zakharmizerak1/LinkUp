// Головна: Landing для гостя, Home для авторизованого. Лише справжні дані з API — без вигаданих людей і подій.
import { readPage } from '../api/pagination.js';
import { h, icon, mount } from '../core/dom.js';
import { getState } from '../core/store.js';
import { activities as activitiesApi, my, feed } from '../api/endpoints.js';
import { activityCard, activityHref, sortAvailableFirst } from '../components/activity-card.js';
import { loading, doneLoading, emptyState, errorState } from '../components/states.js';
import { createPlanButton } from '../components/activity-form.js';
import { getCategoryPrefs } from '../core/session.js';
import { count, parseApiDate } from '../core/format.js';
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
        h('div', {}, h('h2', { id: 'upcoming-title' }, title)),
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
  const step = (n, title, text) => h('li', { class: 'how-step' }, h('span', { class: 'how-num', 'aria-hidden': 'true' }, n), h('div', {}, h('h3', {}, title), h('p', { class: 'muted' }, text)));
  return h('section', { class: 'section how', 'aria-labelledby': 'how-title' },
    h('div', { class: 'container how-grid' },
      h('div', { class: 'stack' },
        h('h2', { id: 'how-title' }, 'Від ідеї до зустрічі за три кроки'),
        h('ol', { class: 'how-steps', role: 'list' },
          step('1', 'Знайди план або запропонуй свій', 'Фільтруй за датою, категорією й містом або створи план за хвилину.'),
          step('2', 'Подай заявку', 'Організатор бачить твоє коротке повідомлення й вирішує, кого прийняти.'),
          step('3', 'Домовтеся в чаті плану', 'Після підтвердження відкривається спільний чат для організатора й учасників.'))),
      h('div', { class: 'how-photos' },
        photo('cafe', 'Літня тераса кав’ярні на розі старої львівської вулиці', { sizes: '(min-width: 1024px) 25vw, 50vw' }),
        photo('park', 'Осінні доріжки Стрийського парку у Львові', { sizes: '(min-width: 1024px) 25vw, 50vw' }))));
}

export function safetyTips() {
  const tip = (iconName, title, text) => h('li', { class: 'tip' }, icon(iconName), h('div', {}, h('h3', {}, title), h('p', { class: 'muted' }, text)));
  return h('section', { class: 'section', 'aria-labelledby': 'safety-title' },
    h('div', { class: 'container' },
      h('div', { class: 'section-head' }, h('div', {}, h('h2', { id: 'safety-title' }, 'Зустрічайся спокійно'))),
      h('ul', { class: 'tips', role: 'list' },
        tip('map-pin', 'Обирай публічні місця', 'Кав’ярня, парк, клуб чи площа, а не чиясь квартира.'),
        tip('lock', 'Не вказуй домашню адресу', 'Місце зустрічі в плані: заклад чи орієнтир, а не адреса проживання.'),
        tip('message-circle', 'Домовляйся в чаті плану', 'Особисті контакти можна дати пізніше, коли ти вже знайомий(-а) з людьми.'))));
}

function landing(container) {
  container.append(h('section', { class: 'hero', 'aria-labelledby': 'hero-title' },
    h('div', { class: 'container hero-grid' },
      h('div', { class: 'hero-copy' },
        h('h1', { id: 'hero-title', class: 'display' }, 'Знайди компанію для планів у Львові'),
        h('p', { class: 'hero-lead' }, 'Прогулянка, настолки, кіно чи пробіжка. Створи план або приєднайся до чужого. Організатор сам вирішує, кого прийняти.'),
        h('div', { class: 'hero-actions' },
          h('a', { class: 'btn btn-primary', href: '/explore' }, 'Переглянути плани', icon('arrow-right')),
          h('a', { class: 'btn btn-secondary', href: '/welcome' }, 'Створити акаунт'))),
      h('div', { class: 'hero-photo' }, photo('view', 'Краєвид на дахи старого Львова з Високого Замку', { eager: true, width: 1280, height: 960 })))));
  upcoming(container);
  container.append(howItWorks(), safetyTips());
}

async function home(container) {
  const { me } = getState();
  const mine = h('div');
  container.append(h('section', { class: 'page container', 'aria-labelledby': 'home-title' },
    h('div', { class: 'page-head' },
      h('div', {}, h('h1', { id: 'home-title' }, `Привіт, ${me.name}`)),
      createPlanButton((a) => navigate(activityHref(a.id)))),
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
  container.append(feedSection());
  upcoming(container, { title: 'Що ще відбувається' });
}

/** «Для тебе» (FR-026): плани з улюблених категорій і від організаторів зі спільними інтересами. */
function feedSection() {
  const body = h('div', {});
  const section = h('section', { class: 'section container', 'aria-labelledby': 'feed-title' },
    h('div', { class: 'section-head' }, h('div', {}, h('h2', { id: 'feed-title' }, 'Для тебе'),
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
