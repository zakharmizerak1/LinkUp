# Архітектура frontend LinkUp

Статус: пропозиція, 28.11.2026. Стек лишається тим самим: HTML, CSS, JavaScript без збирача, без React/Vue/Angular/TypeScript. Перехід на інший стек — лише за окремим погодженням.

## 1. Поточний стан

| Файл | Розмір | Вміст |
| --- | ---: | --- |
| `app/static/index.html` | 9.9 КБ | Оболонка, hero і секції головної, три `<dialog>` |
| `app/static/app.js` | 35.1 КБ, 74 рядки | Уся логіка: API, стан, маршрутизація, рендер 8 сторінок, форми, чат, адмінка |
| `app/static/style.css` | 18.4 КБ, 14 рядків | Мініфіковані основні стилі |
| `app/static/enhancements.css` | 10.3 КБ, 5 рядків | Анкета, чати, сторінки |

Що добре:
- немає залежностей і кроку збирання; CSP `script-src 'self'` дотримано;
- History API-маршрутизація з `startViewTransition`;
- `esc()` застосовано послідовно;
- нативні `<dialog>`, `FormData`.

Проблеми, що заважають розвитку:

| № | Проблема | Наслідок |
| --- | --- | --- |
| A-1 | Увесь код в одному файлі з рядками по 3 000 символів | Неможливо рецензувати diff, легко пропустити `esc()` |
| A-2 | Рендер через рядкові шаблони в `innerHTML` (23 присвоєння) | XSS-ризик від одного пропуску, втрата фокуса і стану при перерендері |
| A-3 | Глобальні змінні `token`, `me`, `categories`… | Стан змінюється з будь-якого місця, гонки між запитами |
| A-4 | `request()` кидає `Error(data.detail)`; для 422 це масив | «[object Object]» в інтерфейсі |
| A-5 | Немає станів завантаження, крім тексту; немає скасування застарілих запитів | Мерехтіння, старі результати перезаписують нові при швидкому введенні фільтра |
| A-6 | Чат опитує сервер кожні 9 с і перемальовує весь список | Втрата позиції прокрутки, зайвий трафік |
| A-7 | Немає дизайн-токенів, кольори захардкоджені | Тема й редизайн неможливі без переписування CSS |
| A-8 | `navigate('/')` для невідомих шляхів, сервер віддає 404 | Невідповідність, немає сторінки 404 |
| A-9 | Фронтенд повторно запитує `/my/activities` всередині деталей активності | Зайвий запит |

## 2. Цільова структура

Нативні ES-модулі (`<script type="module" src="/static/js/main.js">`) підтримуються всіма актуальними браузерами й сумісні з CSP `script-src 'self'`. Без збирача; мініфікацію можна додати пізніше.

```
app/static/
  index.html                 оболонка: skip-link, header, <main id="app">, nav, toasts, <template>-и
  css/
    tokens.css               кольори, типографіка, відступи, анімації; світла й темна тема
    base.css                 reset, типографіка, фокус, утиліти (.visually-hidden)
    layout.css               сітка, header, нижня навігація, сторінки
    components/              button.css, field.css, card.css, chip.css, dialog.css, toast.css, skeleton.css, empty.css
    pages/                   onboarding.css, activity.css, chat.css, profile.css, admin.css
  js/
    main.js                  старт: тема, сесія, маршрутизатор
    api/
      client.js              fetch-обгортка: JSON, помилки, AbortController, 401
      endpoints.js           функції лише для реально наявних маршрутів API
    core/
      router.js              History API, таблиця маршрутів, guard-и доступу, 404
      store.js               мінімальний стан + підписки
      dom.js                 h()/text()/clone(template), без innerHTML для даних
      format.js              дати (Europe/Kyiv), множина в українській мові
      a11y.js                керування фокусом, оголошення для скрінрідера
    components/              toast.js, dialog.js, card.js, chip-group.js, skeleton.js, empty-state.js, form.js
    pages/                   home.js, explore.js, activity.js, create-activity.js, onboarding.js,
                             profile.js, my-activities.js, chats.js, admin.js, not-found.js
  fonts/                     Literata, Onest (WOFF2, субсети cyrillic + latin)
  icons.svg                  Lucide-спрайт
```

## 3. Ключові модулі

### 3.1 API-клієнт

```js
// js/api/client.js
export class ApiError extends Error {
  constructor(status, message, fields = {}) { super(message); this.status = status; this.fields = fields; }
}

export async function api(path, { method = 'GET', body, signal } = {}) {
  const res = await fetch(`/api${path}`, {
    method,
    signal,
    credentials: 'same-origin',               // готово до HttpOnly cookie (SEC-003)
    headers: body ? { 'Content-Type': 'application/json' } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw toApiError(res.status, data);
  return data;
}

function toApiError(status, data) {
  if (Array.isArray(data.detail)) {            // поточний формат Pydantic до REQ-02
    const fields = Object.fromEntries(data.detail.map(e => [e.loc?.at(-1), FIELD_MESSAGES[e.type] ?? 'Перевір це поле']));
    return new ApiError(status, 'Перевір поля форми', fields);
  }
  if (data.fields) return new ApiError(status, data.detail, data.fields);   // цільовий формат REQ-02
  return new ApiError(status, data.detail || STATUS_MESSAGES[status] || 'Щось пішло не так');
}
```

- Сесія — HttpOnly cookie (H-05, 29.11.2026): клієнт не бачить і не зберігає токен, лише прапорець `isSignedIn()` у пам’яті. Стан на старті — `GET /api/auth/session` (без 401 для гостя). Для змінювальних запитів `api/client.js` додає `X-CSRF-Token` із cookie `linkup_csrf` / `__Host-linkup_csrf` і один раз повторює запит після `403 csrf_token`.
- 401 на захищеній дії → подія `auth:required` → діалог входу; введений текст зберігається.
- Кожен список скасовує попередній запит через `AbortController` (фільтри, пошук).
- `endpoints.js` містить лише 21 наявний маршрут. Нових кінцевих точок не вигадувати; потрібне — оформлювати запитом до Codex (див. [SECURITY_BACKLOG.md](../security/SECURITY_BACKLOG.md#запити-до-codex)).

### 3.2 Стан

```js
// js/core/store.js — ~30 рядків
const state = { me: null, categories: [], interests: [], theme: 'system' };
const listeners = new Set();
export const getState = () => state;
export function setState(patch) { Object.assign(state, patch); listeners.forEach(fn => fn(state)); }
export const subscribe = fn => (listeners.add(fn), () => listeners.delete(fn));
```

Стан сторінок (фільтри, курсори пагінації) живе в URL (`?q=&category=&from=`), тому посилання можна поширювати, а «Назад» працює.

### 3.3 Рендер без `innerHTML` для даних

```js
// js/core/dom.js
export function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k.startsWith('on')) el.addEventListener(k.slice(2).toLowerCase(), v);
    else if (k === 'dataset') Object.assign(el.dataset, v);
    else if (v === true) el.setAttribute(k, '');
    else if (v !== false && v != null) el.setAttribute(k, v);
  }
  el.append(...children.flat().filter(c => c != null));   // рядки стають текстовими вузлами
  return el;
}
```

Великі статичні фрагменти — `<template>` в `index.html`, дані вставляються через `textContent`. Так XSS не залежить від того, чи не забули `esc()`.

### 3.4 Маршрутизатор

- Таблиця `{ path: '/activities/:id', page: () => import('./pages/activity.js'), auth: false }`.
- Сторінки завантажуються динамічним `import()` лише при першому відкритті.
- Guard: `auth: true` без сесії → сторінка «Увійди, щоб продовжити» з поверненням на ту саму адресу після входу.
- Guard `role: 'admin'` — лише для відображення; сервер усе одно відповідає 403.
- Після переходу: `document.title`, фокус на `<h1>` сторінки, оголошення для скрінрідера, прокрутка вгору.
- Невідомий шлях → сторінка 404, а не перенаправлення на головну. Для глибоких посилань `/activities/:id` потрібна відповідна серверна адреса (запит до Codex разом зі зміною `frontend_page`).

### 3.5 Форми й валідація

- Нативна валідація (`required`, `minlength`, `pattern="\S.*"`, `type="email"`) + `form.js`, що показує повідомлення біля поля замість спливних підказок браузера.
- Серверні помилки з `ApiError.fields` відображаються на тих самих місцях.
- Кнопка надсилання блокується на час запиту, повторне надсилання неможливе.

### 3.6 Тема

- `tokens.css`: `:root { … }` — світла тема; `@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) { … } }` і `:root[data-theme="dark"] { … }`.
- Перемикач у налаштуваннях: «Як у системі / Світла / Темна», зберігається в `localStorage` (не персональні дані).
- `<meta name="color-scheme" content="light dark">`, `theme-color` для обох тем.

### 3.7 Чат

- Опитування раз на 5–10 с лише для відкритого й видимого чату (`document.visibilityState`), із параметром «після останнього id» після появи курсора в API.
- Нові повідомлення додаються в кінець без перерендеру всього списку; прокрутка вниз лише якщо користувач і так був унизу.
- `aria-live="polite"` для нових чужих повідомлень.
- WebSocket — не зараз; оцінити після появи особистих чатів (окреме погодження).

## 4. Продуктивність

Виміряно 28.11.2026 на локальному Uvicorn, Windows, Chromium (Playwright і Lighthouse через Chrome DevTools MCP, мобільна емуляція з імітованим тротлінгом).

| Показник | Значення | Примітка |
| --- | --- | --- |
| Lighthouse Accessibility / Best Practices / SEO (`/welcome`, mobile) | 95 / 96 / 100 | Провалені аудити: контраст, помилки консолі (404 favicon), CLS не ідеальний |
| CLS (`/welcome`, mobile) | 0.083 | Межа «добре» — 0.1 |
| Вага JS + CSS + HTML | 73.7 КБ без стиснення | Немає GZip/Brotli у відповіді Uvicorn |
| `GET /api/activities` (10 записів) | 4.6 КБ, 29 мс | Локально; N+1 запитів на сервері (SEC-011) |
| Кешування `/static/*` | `ETag`, `Last-Modified`, без `Cache-Control` | Повторні візити роблять умовні запити |
| Шрифти | Системні | Нових запитів немає |
| Фото | Немає | Lazy loading не потрібен поки що |

Performance-оцінку Lighthouse не знімали: інструмент у цьому режимі її не повертає. Трасування продуктивності не виконувалось.

Рекомендації:
1. `GZipMiddleware(minimum_size=1024)` — запит до Codex (зміна backend).
2. Версіоновані імена файлів (`app.3f2a.js`) + `Cache-Control: public, max-age=31536000, immutable` — після появи кроку мініфікації; до того `no-cache` з ETag.
3. Динамічний `import()` для сторінок: головна завантажує ~10 КБ замість 35 КБ.
4. Анімувати лише `transform` і `opacity`; прибрати нескінченні декоративні анімації (зараз 5).
5. Фото: `srcset` 512/1080, `loading="lazy"`, `decoding="async"`, явні `width`/`height` для CLS = 0.
6. Шрифти: `preload` лише для Onest 400; субсети; `font-display: swap`.
7. Debounce фільтрів 300 мс уже є; додати скасування застарілих запитів.

## 5. План міграції (після погодження концепції)

Кожен крок окремо тестується в браузері й не ламає наявні сценарії.

1. **Токени й base.css** — поточний вигляд, але через змінні; виправлення контрасту, фокуса й переповнення на 375 px.
2. **API-клієнт, `dom.js`, `format.js`** — заміна `request()` і показ помилок біля полів (SEC-012), українські множини.
3. **Роутер і поділ на сторінки** — по одній сторінці, починаючи з профілю й «Моїх планів».
4. **Компоненти дизайн-системи** — кнопки, поля, картки, діалоги-аркуші, тости, skeleton.
5. **Візуальна концепція A** — шрифти, палітра, нижня навігація.
6. **Темна тема.**
7. **Нові сторінки** — лише разом із реалізованими API (пошук людей, друзі, сповіщення, карта).

## 6. Тестування frontend

- Сценарії Playwright із [BROWSER_TEST_PLAN.md](BROWSER_TEST_PLAN.md).
- Модульні перевірки `format.js` і `toApiError` можна виконувати в браузері через Playwright, не додаючи Node-залежностей; потребу в Node-тестах оцінити окремо.

## 7. Стан реалізації (29.11.2026)

План міграції виконано для кроків 1–5: монолітний `app.js` замінено ES-модулями, `app.js` лишився точкою входу.

| Шар | Файли |
| --- | --- |
| API | `js/api/client.js` (статуси, скасування, `credentials: 'same-origin'`, CSRF-заголовок), `errors.js` (422 у старому й новому форматі без `input`), `endpoints.js` (лише наявні маршрути) |
| Ядро | `core/dom.js` (без `innerHTML`), `url.js` (`safeUrl`, `safeNextPath`), `format.js` (Europe/Kyiv, DST), `router.js`, `store.js`, `session.js`, `theme.js` |
| Компоненти | `toast`, `dialog` (аркуш на мобільному), `form`, `states`, `activity-card`, `activity-form`, `layout` |
| Сторінки | `home` (Landing/Home), `explore`, `activity`, `auth`, `onboarding`, `profile`, `my-activities`, `chats`, `admin`, `how`, `gate` |

Тести: `tests/frontend/*.test.mjs` (Node без залежностей) і `tests/security/test_frontend_security.py` (заборонені DOM-приймачі, CSP-сумісність, MIME модулів, ліцензії). Після інтеграції з PostgreSQL-бекендом Codex frontend сумісний зі старим і новим форматом 422, часом із суфіксом `Z` і станами `withdrawn/closed/left/removed`.

Деталі плану живуть на прямій адресі `/activities/{id}` (`routePattern` у `core/router.js`); старе `/explore?activity=ID` перенаправляється туди. Списки з серверною пагінацією використовують `api/pagination.js` і `components/load-more.js` («Показати ще»). `/static/` віддається з `Cache-Control: no-cache` (H-12 закрито Codex).

## Соціальний функціонал (гілка `feature/frontend-social`, 01.12.2026)

Функціональний інтерфейс до фінального редизайну. Контракти — `API_CONTRACTS.md` («Соціальний пакет і геопошук»), `SOCIAL_PACKAGE.md` і `app/profiles.py` з гілки Codex `feature/profiles-onboarding` (26c3fbf).

| Модуль | Призначення |
| --- | --- |
| `core/social-model.js` | Чиста модель: `ProfileUpdate`, перевірка кроків, вік, параметри пошуку людей і радіуса, стани дружби (Node-тести `tests/frontend/social.test.mjs`) |
| `api/profile.js` | `persistProfile`: запланований `PUT /api/me/onboarding`, до підключення — сумісний `PUT /api/me` (імʼя, місто, опис, інтереси); довідники |
| `components/profile-sections.js` | Спільні секції анкети й профілю: про себе, цілі, інтереси, компанія, час і місце, профіль, приватність |
| `components/social-actions.js` | Дружба (запит, прийняття, відхилення, відкликання, видалення) і блокування з підтвердженням |
| `pages/onboarding.js` | Сім кроків (`/welcome`); гість — крок «Акаунт» |
| `pages/profile.js` | Розділи профілю + безпека акаунта |
| `pages/people.js` | `/people`: рекомендації зі збігом інтересів, каталог із фільтрами й «Показати ще», профіль `?user=ID` |
| `pages/friends.js` | `/friends`: друзі, вхідні, надіслані, заблоковані |
| `pages/explore.js` | Панель «Поруч зі мною» (радіусний пошук) |
| `pages/activity.js`, `my-activities.js`, `activity-form.js` | Обране, запрошення друзів, приватний план, вкладка «Обране» |

**Непідключені маршрути.** FastAPI відповідає на невідомий маршрут англійським `404 Not Found` (або `405 Method Not Allowed`); `api/errors.js::isRouteMissing` перетворює це на `ApiError.kind = 'unavailable'`, а сторінки показують `unavailableState` замість даних. Власні 404 застосунку українською не плутаються з цим станом. Після підключення backend інтерфейс вмикається без змін коду.

**Приватність.** Чернетка анкети в `sessionStorage` містить лише номер кроку, ID довідників і уподобання; імʼя, дата народження, стать, опис і місто не записуються в браузер. Фільтри людей і центр радіусного пошуку не пишуться в URL; координати округлюються до 3 знаків (~100 м). Геолокація — лише після натискання кнопки. Приватний план вмикається тільки коли сервер віддає поле `visibility`, інакше вибір «Лише запрошені» вимкнено, щоб план не став мовчки публічним.

**Перевірено** (Playwright, локальний SQLite, `LINKUP_ENV=development`): анкета гостя 7 кроків із перевіркою полів, «Назад» без втрати даних, реєстрація й збереження сумісної підмножини; профіль; стани «ще підключається» для людей, рекомендацій, друзів, обраного, запрошень і радіусного пошуку; профіль за ID з чинного `GET /api/users/{id}`; ширина 390 px без горизонтальної прокрутки на нових сторінках; консоль без помилок, крім очікуваних 404 непідключених маршрутів.
