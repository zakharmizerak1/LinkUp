# Передача робіт Codex від Claude Code

Оновлено 29.11.2026: етап Security & Authentication Hardening на базі `main` 76edfb7 (H-01, H-05, H-06, H-10 реалізовано Claude Code). Зворотний бік — [CLAUDE_HANDOFF.md](../CLAUDE_HANDOFF.md). Повний перелік знахідок — [SECURITY_BACKLOG.md](SECURITY_BACKLOG.md).

Перевірено на ізольованих SQLite та PostgreSQL 17 (Compose-проєкт `linkup-claude`, порт 8767): Python — SQLite 271 passed / 15 skipped / 3 xfailed, PostgreSQL 285 passed / 1 skipped / 3 xfailed (зняті xfail: SEC-004, SEC-009, SEC-010 ×2; лишились SEC-005, SEC-007, SEC-016); Node — 25 passed. Playwright на PostgreSQL: реєстрація, вхід, вихід, сесії на двох пристроях, CSRF, створення плану, заявка й відкликання, прийняття, вихід з плану, приватність для гостя, стороннього, заявника, учасника, організатора й адміністратора — [BROWSER_TEST_PLAN](../design/BROWSER_TEST_PLAN.md).

## Зведення

| ID | Тема | Знахідки | Відповідальний | Статус |
| --- | --- | --- | --- | --- |
| H-01 | Гостьова видимість складу й місця зустрічі | SEC-004 | Claude Code | Виконано й перевірено |
| H-02 | Часові зони | SEC-017 | Codex, Claude Code | Виконано й перевірено |
| H-03 | Контроль зовнішніх ключів | SEC-019 | Codex | Виконано й перевірено |
| H-04 | Конкурентні транзакції | SEC-001 | Codex | Виконано й перевірено |
| H-05 | Серверні сесії | SEC-003 | Claude Code | Виконано й перевірено (блокування акаунта — з етапом 10) |
| H-06 | CSRF | SEC-003 | Claude Code | Виконано й перевірено |
| H-07 | Серверна валідація | SEC-013, SEC-016 | Codex | Частково: порожні значення виправлено, довжина `q`/LIKE — відкрито |
| H-08 | Пагінація | SEC-011 | Codex, Claude Code | Відкрито (є лише в адмін-списках) |
| H-09 | Формат помилок | SEC-012 | Codex | Виконано; бажане уточнення повідомлень |
| H-10 | Обмеження частоти | SEC-009, SEC-010 | Claude Code | Виконано й перевірено |
| H-11 | Журнал адміністративних дій | SEC-002 | Codex | Частково: запис є, причини немає |
| H-12 | Кешування статичних файлів | SEC-029 | Codex | Відкрито |
| H-13 | Документація API поза dev | SEC-014 | Codex | Відкрито |

## H-01 · Гостьова видимість (SEC-004) — виконано

Затверджена політика й реалізація: [SECURITY_REQUIREMENTS §4](SECURITY_REQUIREMENTS.md#4-приватні-дані). `activity_dict()` визначає привілейованого читача (організатор або активний `accepted`) і для решти віддає `location`, `latitude`, `longitude` = `null` та лише організатора в `participants`. Нові поля відповіді: `details_visible`, `my_request_id` (ID власної заявки читача). `q` більше не шукає по `location`. Тести: `tests/security/test_privacy.py` (гість, сторонній, заявник, відхилений, учасник, організатор, адміністратор, вихід і виключення, `/api/my/requests`, `/api/chats`, адмін-список, пошук).

## H-02 · Часові зони (SEC-017) — виконано

API перетворює зміщення на UTC і віддає `Z`; frontend вводить і показує `Europe/Kyiv`, надсилає UTC. Перевірено тестом `test_timezone_offset_is_respected`, Node-тестами переходів 28.03.2027 і 25.10.2026 та в браузері на PostgreSQL (19:00 за Києвом → `16:00:00Z`). Залишок: `seed.py` у режимі SQLite створює демо-час через локальний `datetime.now()`.

## H-03 · Зовнішні ключі (SEC-019) — виконано

SQLite: `PRAGMA foreign_keys=ON` на кожному з’єднанні. PostgreSQL: тест `test_foreign_keys_enforced_on_app_engine` вставляє осиротілу заявку й очікує SQLSTATE `23503`.

## H-04 · Конкурентні транзакції (SEC-001) — виконано

`lock_activity()` перед змінами складу й місткості; тест Codex `test_competing_requests_cannot_exceed_capacity` проходить на PostgreSQL.

## H-05 · Серверні сесії — виконано

Реалізація: `app/security.py`, ендпоїнти в `app/main.py`. Опис і відхилення від AUTH-01 (ковзний `expires_at` замість `last_seen_at`) — [SECURITY_REQUIREMENTS §1](SECURITY_REQUIREMENTS.md#стан-реалізації-29112026-appsecuritypy). Схема БД `sessions` не змінювалась. `users.token_version` більше не використовується для автентифікації (лише інкрементується при зміні пароля); колонку можна прибрати окремою міграцією Codex.

Відкрито для Codex: AUTH-12 (стан акаунта `blocked/closed` → відкликати сесії й перевіряти на кожному запиті) разом з етапом 10; P1 `GET /api/me/sessions`, `DELETE /api/me/sessions/{id}`.

## H-06 · CSRF — виконано

`Origin`/`Referer` + double-submit токен, HMAC-прив’язаний до сесії, для всіх змінювальних `/api/` запитів, зокрема входу, реєстрації й виходу. Bearer-клієнти звільнені. **Для deployment (Codex):** за reverse proxy задати `LINKUP_ALLOWED_ORIGINS=https://<домен>` і `LINKUP_ENV=production` (cookie `__Host-…; Secure`). Тести: `tests/security/test_sessions_csrf.py`.

## H-07 · Серверна валідація

Виконано: обрізання пробілів до перевірки довжини (`trim_text`). Відкрито:
- `q` і `city` ≤ 100 символів (xfail `test_search_query_length_is_bounded`);
- екранування `%`, `_`, `\` у ILIKE;
- `extra="forbid"` для тіл запитів (зайві поля → 422).

**Приймання:** xfail-тест довжини проходить; `q=%` шукає буквальний символ.

## H-08 · Пагінація (SEC-011)

- **Зміна.** `GET /api/activities`, `/api/my/*`, `/api/chats`: `limit` 1–50 (типово 20) і `cursor` (за `starts_at, id`) або `offset`.
- **API.** Відповідь `{"items": [...], "next_cursor": "…" | null}`. Для зворотної сумісності — параметр `paginate=1` або нова версія маршруту за погодженням.
- **Frontend.** Після контракту Claude Code додає «Показати ще» в каталог, «Мої плани» й чати.
- **Приймання.** `limit>50` → 422; кількість SQL-запитів на сторінку не залежить від кількості записів.

## H-09 · Формат помилок (SEC-012) — виконано

422 повертає `detail` і `fields` без `input`; frontend показує помилку біля поля. Бажане уточнення: конкретніші українські повідомлення з `ctx` («Мінімум 10 символів» замість «Значення закоротке») — frontend покаже їх без змін коду.

## H-10 · Обмеження частоти — виконано

Таблиця `rate_limit_hits`, міграція `0004_claude_rate_limits` (після `0003_activity_sql`). Значення, ключі й обґрунтування — [SECURITY_REQUIREMENTS §7](SECURITY_REQUIREMENTS.md#7-обмеження-частоти). Перевизначення: `LINKUP_RATE_<NAME>=кількість/секунди`. **Для deployment (Codex):** не вмикати `--forwarded-allow-ips=*`; якщо потрібен реальний IP клієнта за proxy — вказати лише адресу proxy. Без цього всі клієнти за proxy ділитимуть ліміти за IP (безпечно, але суворіше).

## H-11 · Журнал адміністративних дій (SEC-002)

- **Зміна.** Обов’язкове поле `moderation_actions.reason`; IP не зберігати; маршрут `GET /api/admin/actions` із пагінацією.
- **API.** `DELETE /api/admin/activities/{id}` приймає тіло `{"reason": "…"}` (1–500 символів).
- **Frontend.** Після контракту Claude Code додає поле причини в діалог підтвердження.
- **Приймання.** Без причини → 422; кожна дія має запис із виконавцем, часом, ціллю й причиною.

## H-12 · Кешування статичних файлів (SEC-029)

- **Проблема.** `/static/*` віддається без `Cache-Control`, тож браузер евристично кешує ES-модулі й після оновлення може виконувати старий код (відтворено в Playwright 29.11.2026).
- **Зміна.** `Cache-Control: no-cache` для `/static/` (ETag уже є, тож повторні запити отримають 304). Довге кешування — лише після переходу на версіоновані імена файлів.
- **Приймання.** Тест заголовка для `/static/app.js`; після оновлення файлу браузер отримує нову версію без ручного очищення кешу.

## H-13 · Документація API поза dev (SEC-014)

`/docs`, `/redoc`, `/openapi.json` вимикати при `LINKUP_ENV=production`; у dev — локальні ресурси Swagger зафіксованої версії й окрема CSP лише для `/docs`. Глобальну CSP не послаблювати.

## Додаткові потреби frontend

- Адреси для глибоких посилань: деталі плану зараз відкриваються як `/explore?activity=ID`, бо `frontend_page()` пропускає лише фіксований список шляхів. Бажано додати `/activities/{id}` (віддає `index.html`) — тоді frontend перейде на нові адреси без змін API.
- Відкликання заявки й вихід з плану додано в UI (сторінка плану).

## Інтеграція етапу Security & Authentication Hardening

### Зміни API-контракту

| Маршрут | Зміна |
| --- | --- |
| `POST /api/auth/register`, `/login` | Відповідь `{"user": …}` без `token`. Ставлять cookie сесії й нову CSRF-cookie. Потрібні `Origin` і `X-CSRF-Token` |
| `POST /api/auth/logout` | Відкликає лише поточну сесію, стирає cookie |
| `POST /api/auth/logout-all` | Нове: відкликає всі сесії користувача |
| `GET /api/auth/session` | Нове: `{"authenticated", "user"}` без 401, оновлює CSRF-cookie |
| `POST /api/me/password` | Нове: `{"current_password", "new_password"}`; 400 — неправильний поточний; відкликає всі сесії, cookie-клієнт отримує нову |
| Усі змінювальні `/api/` | 403 `{"detail", "code": "csrf_origin" \| "csrf_token"}` без коректного CSRF (крім Bearer); 429 + `Retry-After` за лімітами |
| Відповіді з активністю | Приватні поля `null` для непривілейованого читача; нові `details_visible`, `my_request_id` |
| `GET /api/activities?q=` | Не шукає по `location` |

`docs/API_CONTRACTS.md` (файл Codex) не змінювався: прошу Codex перенести таблицю вище під час інтеграції.

### Потенційні конфлікти з паралельною роботою Codex

| Файл | Що змінено тут | Ризик |
| --- | --- | --- |
| `app/main.py` | Імпорти (`Header` прибрано, `Response`, `security`), CSRF-middleware, `current_user`/`optional_user`, auth-ендпоїнти, `activity_dict`, сигнатура `list_activities` (`request`, `viewer`), рядок `if q:` без `location`, виклики `security.enforce(...)` на початку змінювальних ендпоїнтів | Високий для `list_activities` (H-07 екранування LIKE, H-08 пагінація) і `activity_dict` (SQL-оптимізація). При злитті зберегти: проєкцію приватних полів, відсутність `location` у `q`, `optional_user` замість заголовка |
| `app/models.py` | Нова таблиця `rate_limit_hits` у кінці файлу | Низький |
| `migrations/versions/0004_claude_rate_limits.py` | `down_revision = "0003_activity_sql"` | Якщо Codex додає ревізію після 0003 — у тієї, що зливається другою, перевести `down_revision` на іншу, щоб лишилась одна голова (`alembic heads`) |
| `tests/test_api.py` | Фікстура: `browser_like(c)`, без `_attempts`; токен з cookie через `tests/browser.py::session_token` | Середній, якщо Codex змінює фікстуру. Нові тести Codex мають брати токен через `session_token(client, response)` |
| `app/main.py::frontend_page` | Не змінювався | Пряма адреса `/activities/{id}` — за Codex |

Модуль `app/main.py::_attempts` видалено; тести, що його очищали, мають використовувати `security.reset_rate_limits(db)`.

### Результат інтеграції з main (01.12.2026)

Гілка `integration/security-main-3582ff4` об'єднує `claude/design-security` з `main` на `3582ff4` і документаційним комітом `f512a67` (ADR-009). Конфлікти з таблиці вище розв'язано так:

- **`app/main.py`.** Залишено структуру Codex (`activity_items`, `_serialize_activity`, `ListPage`); правило H-01 перенесено в `_serialize_activity`. Стороннім `participants` тепер порожній, організатор — лише в публічному `host`. `requests` отримує тільки організатор. Пошук `q` — за назвою й описом.
- **Alembic.** Опубліковані ревізії не переписано: `0005_merge_listing_rate_limits` об'єднує `0004_listing_indexes` і `0004_claude_rate_limits`. Тести перевіряють одну голову й upgrade з кожної попередньої гілки; БД стека `linkup-claude` оновилась з `0004_claude_rate_limits` до `0005`. Наступна ревізія Codex має мати `down_revision = "0005_merge_listing_rate_limits"`.
- **`LINKUP_ENV`.** Одне джерело — `app/security.py` (`DEVELOPMENT`/`PRODUCTION`); production за замовчуванням. Тести явно вмикають `development` у `tests/conftest.py`. У production без `LINKUP_SECRET` застосунок не стартує (раніше генерував файл).
- **Frontend.** Підключено `paginate`/`limit`/`offset` і «Показати ще» (каталог, «Мої плани», журнал модерації), діалог причини для `DELETE /api/admin/activities/{id}`, прямі адреси `/activities/{id}`.

Для Codex: пакет із [NEXT_DATABASE_PACKAGE](../NEXT_DATABASE_PACKAGE.md) нові Activity-поля мають проходити через `_serialize_activity`, а приватні — додаватися лише за `privileged`. Регресійні тести: `tests/security/test_privacy.py`.

## Frontend соціального пакета: залежності від backend (01.12.2026)

Гілка `feature/frontend-social` від `a4ecbfe`. Frontend викликає лише задокументовані маршрути; поки їх немає, показує стан «ще підключається» (див. `FRONTEND_ARCHITECTURE.md`, «Соціальний функціонал»).

| Маршрут | Що очікує frontend | Стан |
| --- | --- | --- |
| `GET /api/goals` | `[{id, name}]`, як інші довідники | заплановано |
| `GET /api/me` | Адитивно поля `read_profile`: `birth_date`, `gender`, `photo_key`, `onboarding_completed`, `visibility`, `preferences`, `interest_ids`, `goal_ids`, `preferred_category_ids` | заплановано; ознака — наявність `visibility` і `preferences` |
| `PUT /api/me/onboarding` | Тіло `ProfileUpdate`; 422 з `fields` за назвами полів (`birth_date`, `age_max`, `preferences.*`) | заплановано |
| `GET /api/users` | Параметри `PeopleSearch`, списки повтором ключа; `Page<{id,name,bio,age,district_id}>` | заплановано |
| `GET /api/users/{id}` | Зараз `{id,name,city,bio,interests}`; frontend приймає й нову проєкцію; 404 для прихованого чи заблокованого | чинний |
| `GET /api/recommendations/users` | `Page<{id,name,common_interests,match_percent}>`; `common_interests` — число або масив назв | заплановано |
| `/api/friendships`, `/api/me/blocks`, `/api/me/favorites`, `/api/activities/{id}/invitations/{user_id}` | За таблицею в `API_CONTRACTS.md`; 409 з українським `detail` для конфлікту переходу | заплановано |
| `GET /api/activities?sort=distance&lat&lon&radius_km` | `distance_km` у кожному елементі; без нього frontend вважає параметри проігнорованими | заплановано |
| `ActivityIn.visibility`, `Activity.visibility` | `public`/`private`; frontend надсилає поле лише коли бачить його у відповідях | заплановано |

Потрібні рішення Codex: домен кодів `gender` (frontend пропонує `female`, `male`, `other`) і `activity_format` (`offline`, `online`, `mixed`); список запрошених для організатора (`GET`), щоб кнопки «Запросити» показували збережений стан; адаптер має повертати 404 `detail` українською для недоступної цілі, щоб її не сплутати з непідключеним маршрутом. `app/main.py::frontend_page` доповнено сторінками `people` і `friends` — це єдина зміна серверного файла в гілці.
