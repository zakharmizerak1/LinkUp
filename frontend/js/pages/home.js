// Головна: лендинг для гостя, особиста головна після входу. Лише справжні дані з API.
import { h, icon, mount } from '../core/dom.js';
import { getState } from '../core/store.js';
import { navigate } from '../core/router.js';
import { api } from '../api.js';
import { formatTime, formatDate, parseApiDate } from '../core/format.js';
import { activityCard, activityHref } from '../components/activity-card.js';
import { loading, doneLoading, emptyState, errorState } from '../components/states.js';
import { createButton } from '../components/activity-form.js';
import { districtLine } from '../components/district-line.js';

const openActivity = (saved) => navigate(activityHref(saved.id));

function photo(name, alt) {
  return h('img', {
    src: `/static/img/photos/${name}-1280.webp`,
    srcset: `/static/img/photos/${name}-640.webp 640w, /static/img/photos/${name}-1280.webp 1280w`,
    sizes: '100vw', alt, width: 1280, height: 853, loading: 'lazy', decoding: 'async',
  });
}

/** Блок зі списком карток, що сам завантажує дані й показує помилку з повтором. */
function cardsSection({ id, title, link, fetchItems, empty }) {
  const list = h('div');
  const section = h('section', { class: 'section', 'aria-labelledby': id },
    h('div', { class: 'container' },
      h('div', { class: 'section-head' }, h('h2', { id, class: 'board-title' }, title), link), list));
  const load = async () => {
    loading(list, 'Завантаження', 3);
    try {
      const items = await fetchItems();
      doneLoading(list);
      mount(list, items.length ? h('div', { class: 'card-grid' }, items.map((a) => activityCard(a))) : emptyState(empty));
    } catch (error) {
      doneLoading(list);
      mount(list, errorState(error, load));
    }
  };
  load();
  return section;
}

const upcoming = () => cardsSection({
  id: 'upcoming-title',
  title: 'Відправлення',
  link: h('a', { class: 'btn btn-secondary', href: '/explore' }, 'Усі плани', icon('arrow-right')),
  fetchItems: async () => (await api('/activities?limit=6')).items,
  empty: {
    iconName: 'calendar', title: 'Поки що планів немає', text: 'Стань першою людиною, яка запропонує зустріч.',
    action: getState().me ? createButton(openActivity) : h('a', { class: 'btn btn-primary', href: '/register' }, 'Створити акаунт'),
  },
});

/** Мої найближчі: ті, що веду, і ті, куди мене прийняли. */
const mine = () => cardsSection({
  id: 'mine-title',
  title: 'Твої найближчі',
  link: h('a', { class: 'btn btn-secondary', href: '/my-activities' }, 'Мої плани', icon('arrow-right')),
  fetchItems: async () => {
    const { hosting, joined } = await api('/my/activities');
    const now = Date.now();
    return [...hosting, ...joined.filter((a) => a.my_role === 'accepted')]
      .filter((a) => a.status === 'open' && parseApiDate(a.starts_at) > now)
      .sort((a, b) => parseApiDate(a.starts_at) - parseApiDate(b.starts_at))
      .slice(0, 6);
  },
  empty: { iconName: 'calendar', title: 'Найближчих планів поки немає', text: 'Приєднайся до чужого плану або запропонуй свій.', action: h('a', { class: 'btn btn-primary', href: '/explore' }, 'Знайти план') },
});

function howItWorks() {
  const step = (n, title, text) => h('li', { class: 'how-step' }, h('span', { class: 'how-num', 'aria-hidden': 'true' }, n), h('h3', {}, title), h('p', { class: 'muted' }, text));
  return h('section', { class: 'how-band', 'aria-labelledby': 'how-title' },
    photo('park', 'Осінні доріжки Стрийського парку у Львові'),
    h('div', { class: 'container how-band-inner' },
      h('h2', { id: 'how-title' }, 'Від ідеї до зустрічі'),
      h('ol', { class: 'how-steps', role: 'list' },
        step('01', 'Знайди або запропонуй план', 'Фільтруй за датою, категорією й районом або створи свій за хвилину.'),
        step('02', 'Подай заявку', 'Організатор бачить твоє коротке повідомлення й вирішує, кого прийняти.'),
        step('03', 'Зустрічайтеся', 'Після підтвердження відкривається точне місце зустрічі. Друзям можна писати повідомлення.'))));
}

/** Смуга «Обери лінію»: шість районів Львова як лінії маршрутів; кожна веде до планів району. */
function linesBand() {
  const { districts } = getState();
  if (!districts.length) return null;
  return h('section', { class: 'lines-band', 'aria-labelledby': 'lines-title' },
    h('div', { class: 'container lines-inner' },
      h('h2', { id: 'lines-title', class: 'lines-title' }, 'Обери лінію'),
      h('ul', { class: 'lines-list', role: 'list' }, districts.map((d) => h('li', {},
        h('a', { href: `/explore?district_id=${d.id}` }, districtLine(d.id, { size: 'lg' }), h('span', {}, d.name)))))));
}

function bandSearch() {
  const input = h('input', { class: 'band-search-input', type: 'search', id: 'band-q', name: 'q', maxlength: 100, placeholder: 'Настолки, біг, кіно…', autocomplete: 'off', enterkeyhint: 'search' });
  const form = h('form', { class: 'band-search', role: 'search', action: '/explore' },
    h('label', { class: 'visually-hidden', for: 'band-q' }, 'Що шукаєш'), input,
    h('button', { type: 'submit', class: 'band-search-go', 'aria-label': 'Знайти' }, icon('arrow-right')));
  form.addEventListener('submit', (e) => {
    e.preventDefault();
    const q = input.value.trim();
    navigate(q ? `/explore?q=${encodeURIComponent(q)}` : '/explore');
  });
  return form;
}

/** Табличка «Найближчий план» у жовтій смузі. Порожня, поки немає даних. */
function nextPlanSlot() {
  const slot = h('div', { class: 'next-slot' });
  api('/activities?limit=6').then(({ items }) => {
    const a = items.find((x) => x.free_places > 0) || items[0];
    if (!a) return;
    mount(slot, h('a', { class: 'next-plan', href: activityHref(a.id) },
      h('span', { class: 'next-k' }, 'Найближчий план'),
      h('time', { class: 'next-t', datetime: a.starts_at }, formatTime(a.starts_at)),
      h('span', { class: 'next-n' }, a.title),
      h('span', { class: 'next-m' }, districtLine(a.district_id), formatDate(a.starts_at))));
  }).catch(() => {});
  return slot;
}

function safetyTips() {
  const tip = (iconName, title, text) => h('li', { class: 'tip' }, icon(iconName), h('div', {}, h('h3', {}, title), h('p', { class: 'muted' }, text)));
  return h('section', { class: 'section', 'aria-labelledby': 'safety-title' },
    h('div', { class: 'container' },
      h('div', { class: 'section-head' }, h('h2', { id: 'safety-title', class: 'board-title' }, 'Зустрічайся спокійно')),
      h('ul', { class: 'tips', role: 'list' },
        tip('map-pin', 'Обирай публічні місця', 'Кав’ярня, парк, клуб чи площа, а не чиясь квартира.'),
        tip('lock', 'Не вказуй домашню адресу', 'Місце зустрічі — заклад чи орієнтир. Його бачать лише прийняті учасники.'),
        tip('message-circle', 'Пиши друзям', 'Особисті повідомлення доступні лише між друзями.'))));
}

function hero(title, lead, actions) {
  return h('section', { class: 'signal-band hero', 'aria-labelledby': 'hero-title' },
    h('div', { class: 'container hero-grid' },
      h('div', { class: 'hero-copy' },
        h('h1', { id: 'hero-title', class: 'display' }, title),
        lead ? h('p', { class: 'hero-lead' }, lead) : null,
        bandSearch(),
        h('div', { class: 'hero-actions' }, actions)),
      nextPlanSlot()));
}

export const homePage = {
  title: () => (getState().me ? 'Головна' : 'Компанія для спільних планів у Львові'),
  render(container) {
    const { me } = getState();
    if (me) {
      const first = me.name.split(/\s+/)[0];
      container.append(hero(`Куди йдемо, ${first}?`, null, createButton(openActivity)), mine());
      const lines = linesBand();
      if (lines) container.append(lines);
      container.append(upcoming());
      return;
    }
    container.append(hero('Куди йдемо сьогодні?',
      'Компанія для прогулянок, настолок, кіно й пробіжок у Львові. Створи план або приєднайся до чужого — організатор сам вирішує, кого прийняти.',
      [h('a', { class: 'btn btn-primary', href: '/register' }, 'Створити акаунт', icon('arrow-right')),
        h('a', { class: 'btn btn-secondary', href: '/explore' }, 'Переглянути плани')]));
    const lines = linesBand();
    if (lines) container.append(lines);
    container.append(upcoming(), howItWorks(), safetyTips());
  },
};
