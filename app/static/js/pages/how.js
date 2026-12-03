// «Як це працює»: пояснення процесу й поради з безпеки. Без вигаданих цифр і відгуків.
import { h, icon } from '../core/dom.js';
import { safetyTips, photo } from './home.js';

export const howPage = {
  title: 'Як це працює',
  render(container) {
    const step = (n, title, text) => h('li', { class: 'how-step' }, h('span', { class: 'how-num', 'aria-hidden': 'true' }, n), h('div', {}, h('h2', { class: 'h3' }, title), h('p', { class: 'muted' }, text)));
    container.append(
      h('section', { class: 'page container', 'aria-labelledby': 'how-page-title' },
        h('div', { class: 'how-grid' },
          h('div', { class: 'stack' },
            h('h1', { id: 'how-page-title' }, 'Спільні плани без зайвих формальностей'),
            h('p', { class: 'muted' }, 'LinkUp допомагає знайти компанію для конкретної справи: прогулянки, гри, кіно чи тренування. Це не сервіс знайомств: тут домовляються про спільні плани.'),
            h('ol', { class: 'how-steps', role: 'list' },
              step('01', 'Знайди план', 'У каталозі зібрано майбутні плани з датою, категорією й кількістю вільних місць.'),
              step('02', 'Подай заявку', 'Коротко напиши організатору, чому хочеш приєднатися. Він вирішує, кого прийняти.'),
              step('03', 'Домовся в чаті', 'Після підтвердження відкривається спільний чат плану для організатора й учасників.'),
              step('04', 'Або створи свій', 'Вкажи, що, коли й де, і обери, скільки людей тобі потрібно.')),
            h('div', { class: 'hero-actions' },
              h('a', { class: 'btn btn-primary', href: '/explore' }, 'Переглянути плани', icon('arrow-right')))),
          h('div', { class: 'how-photos' },
            photo('square', 'Фасад старого будинку на площі Ринок у Львові', { sizes: '(min-width: 1024px) 25vw, 50vw', height: 812 }),
            photo('park', 'Осінні доріжки Стрийського парку у Львові', { sizes: '(min-width: 1024px) 25vw, 50vw' })))),
      safetyTips());
  },
};
