# Контракти API LinkUp

Нижче наведено чинні JSON-маршрути FastAPI. Ідентифікатори у прикладах умовні. Браузер авторизується HttpOnly-cookie серверної сесії, а кожен POST, PUT, PATCH і DELETE додатково несе заголовок `X-CSRF-Token` з cookie CSRF і перевіряється за `Origin` або `Referer` (ADR-008, розділ «Сесії, CSRF і ліміти»). Клієнти поза браузером передають той самий непрозорий токен як `Authorization: Bearer <token>`; такі запити не потребують CSRF. JSON передається як `Content-Type: application/json`. До публічних маршрутів можна звертатись анонімно. Формат помилки — `{"detail":"Недостатньо прав"}`, для 422 від валідатора відповідь має вигляд `{"detail":"Перевір поля форми","fields":{"password":"Значення закоротке"}}`. Значення з запиту не повертаються. Інші помилки можуть містити тільки `detail`. Клієнт не має залежати від тексту повідомлення. Успішний 204 не містить JSON.

## Реалізовані маршрути

| Метод і URL | Доступ | Параметри | Тіло | Успіх | Помилки | Приклад запиту |
| --- | --- | --- | --- | --- | --- | --- |
| `GET /api/health` | Будь-хто | — | — | 200 Health | — | `GET /api/health` |
| `POST /api/auth/register` | Будь-хто | — | RegisterIn | 201 Auth | 400 interest_id; 409 email; 422 валідація; 429 ліміт | `POST /api/auth/register` |
| `POST /api/auth/login` | Будь-хто | — | LoginIn | 200 Auth | 401 дані входу; 422 валідація; 429 ліміт | `POST /api/auth/login` |
| `POST /api/auth/logout` | Власник сесії | — | — | 200 Health; відкликає поточну сесію й очищає cookie | 401 авторизація; 403 CSRF | `POST /api/auth/logout` |
| `POST /api/auth/logout-all` | Власник сесії | — | — | 200 Health; відкликає всі сесії користувача | 401 авторизація; 403 CSRF | `POST /api/auth/logout-all` |
| `GET /api/auth/session` | Будь-хто | — | — | 200 Session; гість отримує `authenticated:false` без 401; оновлює CSRF-cookie | — | `GET /api/auth/session` |
| `POST /api/me/password` | Власник сесії | — | PasswordIn | 200 Health; відкликає інші сесії, для cookie-клієнта видає нову | 400 поточний пароль; 401 авторизація; 403 CSRF; 422 валідація або той самий пароль; 429 ліміт | `POST /api/me/password` |
| `GET /api/me` | Власник токена | — | — | 200 User | 401 авторизація | `GET /api/me` |
| `PUT /api/me` | Власник токена | — | ProfileIn | 200 User | 400 interest_id; 401 авторизація; 422 валідація | `PUT /api/me` |
| `GET /api/users/{user_id}` | Будь-хто | user_id: int | — | 200 PublicUser | 404 профіль; 422 параметр | `GET /api/users/2` |
| `GET /api/categories` | Будь-хто | — | — | 200 Lookup[] | — | `GET /api/categories` |
| `GET /api/interests` | Будь-хто | — | — | 200 Lookup[] | — | `GET /api/interests` |
| `GET /api/districts` | Будь-хто | — | — | 200 Lookup[] | — | `GET /api/districts` |
| `GET /api/activities` | Будь-хто, токен додає власний стан заявки | city, category_id, category_ids, from_date, to_date, q, spots, max_budget, параметри сторінки | — | 200 Activity[] або Page<Activity> | 422 фільтр | `GET /api/activities?category_ids=2&category_ids=3&spots=true` |
| `POST /api/activities` | Користувач | — | ActivityIn | 201 Activity з requests | 400 категорія, район або дата; 401 авторизація; 422 валідація | `POST /api/activities` |
| `GET /api/activities/{activity_id}` | Будь-хто для відкритої чи завершеної. Скасовану читають організатор та учасники зафіксованого складу | activity_id: int | — | 200 Activity, з requests для організатора | 404 активність; 422 параметр | `GET /api/activities/12` |
| `PUT /api/activities/{activity_id}` | Організатор відкритої майбутньої активності | activity_id: int | ActivityIn | 200 Activity з requests | 400 дата, довідник чи місткість; 401/403 доступ; 404 активність; 409 стан; 422 валідація | `PUT /api/activities/12` |
| `DELETE /api/activities/{activity_id}` | Організатор | activity_id: int | — | 204 без тіла | 401/403 доступ; 404 активність; 409 стан; 422 параметр | `DELETE /api/activities/12` |
| `POST /api/activities/{activity_id}/complete` | Організатор після початку | activity_id: int | — | 204 без тіла | 401/403 доступ; 404 активність; 409 час або стан; 422 параметр | `POST /api/activities/12/complete` |
| `DELETE /api/activities/{activity_id}/participants/{participant_id}` | Організатор або сам учасник до початку | activity_id і participant_id: int; participant_id — ID користувача | — | 204 без тіла | 401/403 доступ; 404 активність або учасник; 409 час або стан; 422 параметр | `DELETE /api/activities/12/participants/3` |
| `POST /api/activities/{activity_id}/requests` | Інший авторизований користувач | activity_id: int | RequestIn | 201 Request | 400 власна активність; 401 доступ; 404 активність; 409 стан, дубль чи місця; 422 валідація | `POST /api/activities/12/requests` |
| `PATCH /api/requests/{request_id}` | Організатор приймає чи відхиляє. Заявник відкликає | request_id: int | StatusIn | 200 Decision | 400 недопустиме рішення; 401/403 доступ; 404 заявка; 409 стан чи місця; 422 валідація | `PATCH /api/requests/90` |
| `GET /api/my/activities` | Організатор своїх активностей | параметри сторінки | — | 200 Activity[] або Page<Activity> з requests | 401 авторизація; 422 параметри | `GET /api/my/activities` |
| `GET /api/my/requests` | Заявник, тільки власні | параметри сторінки | — | 200 RequestHistory[] або Page<RequestHistory> | 401 авторизація; 422 параметри | `GET /api/my/requests` |
| `GET /api/chats` | Власник токена, тільки доступні групові чати | параметри сторінки | — | 200 Chat[] або Page<Chat> | 401 авторизація; 422 параметри | `GET /api/chats` |
| `GET /api/chats/{conversation_id}/messages` | Організатор або член зафіксованого складу | conversation_id: int; limit 1–200, типово 100 | — | 200 Message[] | 401 авторизація; 404 недоступний чат; 422 параметр | `GET /api/chats/8/messages?limit=20` |
| `POST /api/chats/{conversation_id}/messages` | Організатор або учасник відкритої активності | conversation_id: int | MessageIn | 201 Message | 401 авторизація; 404 недоступний або закритий чат; 422 текст | `POST /api/chats/8/messages` |
| `GET /api/admin/overview` | Адміністратор | — | — | 200 Overview | 401/403 доступ | `GET /api/admin/overview` |
| `GET /api/admin/users` | Адміністратор | limit 1–250, типово 100; offset ≥0, типово 0 | — | 200 AdminUser[] | 401/403 доступ; 422 параметри | `GET /api/admin/users?limit=25` |
| `GET /api/admin/activities` | Адміністратор | limit 1–250, типово 100; offset ≥0, типово 0 | — | 200 Activity[] | 401/403 доступ; 422 параметри | `GET /api/admin/activities?limit=25` |
| `GET /api/admin/actions` | Адміністратор | limit 1–50, типово 20; offset 0–2147483647, типово 0 | — | 200 Page<AdminAction> | 401/403 доступ; 422 параметри | `GET /api/admin/actions?limit=20` |
| `DELETE /api/admin/activities/{activity_id}` | Адміністратор | activity_id: int | AdminCancelIn | 204 без тіла; скасування записується в аудит | 401/403 доступ; 404 активність; 409 стан; 422 параметр або причина | `DELETE /api/admin/activities/12` |

`DELETE` активності означає скасування зі збереженням заявок і чату. Заявки `pending` закриваються при скасуванні чи завершенні. Назовні стани заявки — `pending`, `accepted`, `rejected`, `withdrawn`, `closed`, `left`, `removed`. Останні два стани звільняють місце. Чат скасованої чи завершеної активності доступний зафіксованому складу для читання.

### Параметри й приклади тіл запитів

- **RegisterIn** — `{"name":"Олена","email":"olena@example.test","password":"example-passphrase","city":"Львів","interest_ids":[1,2]}`. Ім’я 2–80, email 5–255, пароль 10–128 символів. Місто до 100 і список інтересів необов’язкові. Email нормалізується.
- **LoginIn** — `{"email":"olena@example.test","password":"example-passphrase"}`. Email і пароль обов’язкові.
- **ProfileIn** — `{"name":"Олена","city":"Львів","bio":"Люблю прогулянки","interest_ids":[2]}`. Ім’я обов’язкове. Опис до 1000, місто до 100, інтереси за ID. PUT замінює передані дані профілю, пропущені додаткові поля цього тіла мають порожні значення.
- **ActivityIn** — `{"title":"Вечірня прогулянка","category_id":2,"city":"Львів","starts_at":"2027-01-20T18:00:00+02:00","max_participants":4,"location":"Центр","budget":0,"latitude":49.84,"longitude":24.03}`. Заголовок 3–140, місто 2–100, місткість 2–100. Опис до 3000 і місце до 160 можна пропустити. Додаткові поля `district_id`, `budget` у гривнях з двома десятковими знаками, `latitude` і `longitude` разом, `age_min`, `age_max` від 0 до 150, `activity_format` до 32 символів. У старому PUT пропуск цих семи полів зберігає їх поточний стан, явний null очищає. Парні координати потрібно передавати або очищати разом. Дата зі зміщенням перетворюється на UTC. Дати без зміщення API трактує як UTC для сумісності. Відповіді серіалізують часові мітки як ISO 8601 в UTC із суфіксом `Z`.
- **Пошук активностей** — `city` і `q` рядки до 100 символів. `%`, `_`, `/` і зворотна скісна риска шукаються буквально. `q` шукає в назві, описі та місці. `category_id` int, `category_ids` повторювані int. Категорії об’єднуються через АБО, інші фільтри — через І. `from_date` і `to_date` включно, ISO 8601. Для дня у Львові клієнт передає відповідні часові межі. `spots` boolean за замовчуванням false. `max_budget` десяткове невід’ємне число, активності з невідомим бюджетом такий фільтр виключає. Порядок `starts_at`, `id`.
- **RequestIn** — `{"message":"Є вільний вечір"}`, необов’язковий рядок до 500.
- **StatusIn** — `{"status":"accepted"}`. Допустимий ввід `accepted`, `rejected`, `withdrawn`.
- **MessageIn** — `{"body":"До зустрічі!"}`, від 1 до 2000 символів, після обрізання пробілів текст має залишатися непорожнім.

- **AdminCancelIn** — `{"reason":"Зміна графіка"}`. Причина обов’язкова й має 1–500 символів після обрізання крайніх пробілів. Без тіла або з порожньою причиною — 422. Перед випуском UI має зібрати причину в діалозі та передати JSON; наявний виклик без тіла потребує адаптації. Скасування та запис причини фіксуються однією транзакцією.

### Пагінація

Каталог активностей, «Мої активності», «Мої заявки» та список чатів приймають `paginate=true` або явно передані `limit` чи `offset`. У цьому режимі відповідь має форму `{"items":[...],"next_offset":20}`. Наступний запит повторює фільтри й передає отриманий offset. `next_offset: null` означає кінець списку. Типові значення — 20 і 0. Межі — `limit=1..50`, `offset=0..2147483647`. Без параметрів чинний клієнт отримує масив. Історія повідомлень та старі адміністративні списки використовують свої чинні ліміти. Однакові дати сортуються за ID. Зміни даних між запитами можуть зрушити offset.

Приклад `GET /api/activities?paginate=true&limit=20&offset=20&spots=true`. Фільтрація за місцями виконується перед вибором сторінки. Журнал адміністратора завжди повертає Page. Приклад елемента `{"id":1,"actor_id":2,"target_activity_id":12,"action":"cancel_activity","reason":"Зміна графіка","created_at":"2027-01-19T16:00:00Z"}`. Старі записи журналу можуть мати `reason: null`.

### Структури та приклади відповідей

```json
{
  "Health": {"status":"ok"},
  "Session": {"authenticated":true,"user":{"id":2,"name":"Олена","email":"olena@example.test","city":"Львів","bio":"","role":"user","interests":[]}},
  "PasswordIn": {"current_password":"<поточний>","new_password":"<щонайменше 10 символів>"},
  "Auth": {"user":{"id":2,"name":"Олена","email":"olena@example.test","city":"Львів","bio":"","role":"user","interests":[{"id":1,"name":"Спорт"}]}},
  "User": {"id":2,"name":"Олена","email":"olena@example.test","city":"Львів","bio":"","role":"user","interests":[{"id":1,"name":"Спорт"}]},
  "PublicUser": {"id":2,"name":"Олена","city":"Львів","bio":"","interests":["Спорт"]},
  "Lookup": {"id":2,"name":"Прогулянки"},
  "Activity": {
    "id":12,"title":"Вечірня прогулянка","description":"","category":{"id":2,"name":"Прогулянки"},
    "city":"Львів","location":"Центр","starts_at":"2027-01-20T16:00:00Z","max_participants":4,
    "participant_count":1,"spots_left":3,"host":{"id":2,"name":"Олена","city":"Львів"},
    "my_request_status":null,"my_request_id":null,"details_visible":true,"status":"open","district_id":null,"budget":0,"latitude":49.84,"longitude":24.03,
    "age_min":null,"age_max":null,"activity_format":null,"participants":[{"id":2,"name":"Олена","city":"Львів","role":"host"}],
    "requests":[{"id":90,"status":"pending","message":"Є вільний вечір","user":{"id":3,"name":"Марко","city":"Львів"}}]
  },
  "Request":{"id":90,"status":"pending","message":"Є вільний вечір"},
  "Decision":{"id":90,"status":"accepted"},
  "Message":{"id":14,"body":"До зустрічі!","created_at":"2027-01-19T16:15:00Z","sender":{"id":2,"name":"Олена"}},
  "Overview":{"users":2,"activities":1,"completed_activities":0,"pending_requests":1},
  "AdminUser":{"id":2,"name":"Олена","email":"olena@example.test","city":"Львів","role":"user","created_at":"2027-01-19T16:00:00Z"}
}
```

`RequestHistory` має поля `id`, `status`, `message`, `created_at`, `activity` (повний Activity без requests). `Chat` має `conversation_id`, `activity` (Activity без requests), `last_message` (null або `{"body":"До зустрічі!","created_at":"2027-01-19T16:15:00Z","sender_id":2}`). Позначення `[]` означає масив відповідних об’єктів. Учасники мають `role` host чи participant, `status` активності — open, completed, cancelled. `requests` додається лише на зазначених маршрутах.

## Приватність активностей

Усі маршрути, що повертають Activity (каталог і його сторінки, деталі, створення й редагування, «Мої активності», «Мої заявки», чати, адмінський список), використовують одну серверну проєкцію. `location`, `latitude`, `longitude` і список `participants` отримують лише організатор і підтверджені учасники, які не вийшли й не були виключені; для них `details_visible: true`. Гість, сторонній користувач, заявник із заявкою pending, rejected чи withdrawn, а також той, хто вийшов або був виключений, отримує `location`, `latitude` і `longitude` як `null`, порожній `participants` і `details_visible: false`. Публічна картка організатора завжди в полі `host`. Поле `requests` отримує лише організатор. Пошук `q` шукає за назвою й описом, але не за `location`. `my_request_id` дозволяє заявнику відкликати власну заявку через `PATCH /api/requests/{id}` зі статусом `withdrawn`.

## Сесії, CSRF і ліміти

- **Сесія.** Непрозорий випадковий токен; у БД зберігається лише SHA-256. Cookie `linkup_session` (production: `__Host-linkup_session`) з `HttpOnly`, `SameSite=Lax`, `Path=/`, у production також `Secure`. Тривалість — до 12 год, без активності — 2 год. Вхід, реєстрація й зміна пароля видають новий токен і відкликають ту сесію, з якою прийшов браузер.
- **CSRF.** Cookie `linkup_csrf` (production: `__Host-linkup_csrf`) читається JavaScript і повторюється в `X-CSRF-Token`. Сервер перевіряє `Origin` (або `Referer`, якщо `Origin` немає) і прив'язку токена до сесії. Відмова — 403 з `code: "csrf_origin"` або `"csrf_token"`; на `csrf_token` клієнт один раз оновлює токен через `GET /api/auth/session` і повторює запит.
- **Ліміти.** 429 з `Retry-After` у секундах і українським `detail`. Значення й ключі описані в [SECURITY_REQUIREMENTS](security/SECURITY_REQUIREMENTS.md), кожне можна змінити змінною `LINKUP_RATE_<NAME>=count/seconds`.

## HTML-маршрут і середовище

`GET /activities/{id}` з додатним цілим ID повертає HTML-оболонку; frontend показує на цій адресі сторінку плану, а старі посилання `/explore?activity={id}` перенаправляє на неї. Дані й доступ визначає `GET /api/activities/{id}`. Нечисловий або непозитивний ID отримує 422 від сервера. Для HTML-оболонки й статичних файлів використовується `Cache-Control: no-cache` для перевірки свіжості перед повторним використанням. API зберігає `no-store`.

Режим production діє за замовчуванням: лише явне `LINKUP_ENV=dev` або `development` вмикає Swagger, ReDoc і HTTP OpenAPI, cookie без префікса `__Host-` і без `Secure` та автоматичний локальний секрет. Порожнє, невідоме чи помилково написане значення працює як production: документація повертає 404, cookie мають `__Host-` і `Secure`, а без `LINKUP_SECRET` застосунок не стартує. Браузери приймають `Secure`-cookie з `http://localhost` і `http://127.0.0.1`; для інших HTTP-адрес у локальній розробці потрібне `LINKUP_ENV=development`. За reverse proxy задай `LINKUP_ALLOWED_ORIGINS`. Поточна CSP може блокувати ресурси Swagger у dev.

## Заплановано

| Сценарій | Стан контракту |
| --- | --- |
| Багатокроковий onboarding, цілі, уподобання, видимість і фото | Профільні таблиці підготовлені. Наявні register і PUT me підтримують чинну анкету. Нові маршрути та формат запису узгоджуються перед інтеграцією. |
| Відновлення пароля і підтвердження email | Таблиця підготовлена для reset. Публічні endpoints, доставка листів, 18+ та верифікація email залишаються окремою роботою. |
| Окремий пошук людей, рекомендації та історія пошуку | Публічні контракти плануються. Поточний GET users з ID повертає один профіль. |
| Радіус, сортування за відстанню та карта | SQL-функція відстані доступна для реалізації. Поточний пошук не приймає радіус або центр. |
| Адмінредагування довідників і блокування користувачів | Наявні публічні довідники доступні для читання. Управління категоріями, інтересами й акаунтами планується. |
| Соціальні зв’язки, особисті чати, сповіщення, відгуки | Заплановано за ТЗ. Наявний чат є груповим. |

[Технічне завдання](REQUIREMENTS.md) · [Критерії приймання](ACCEPTANCE_CRITERIA.md)

## Соціальний пакет і геопошук

Перелічені маршрути заплановані. Серверні операції, умови видимості та залежності описані в [соціальному пакеті](SOCIAL_PACKAGE.md). Усі нові маршрути вимагають автентифікації. Для списків використовуються `offset`, `limit` і відповідь `{items, next_offset}`.

| Метод і шлях | Вхід і відповідь |
| --- | --- |
| GET /api/me/blocks | Список `{user_id, created_at}` для власних блокувань. |
| PUT /api/me/blocks/{user_id} · DELETE /api/me/blocks/{user_id} | Порожнє тіло, 204. Повтор ідемпотентний, самоблокування — 422. |
| GET /api/friendships | Список `{user_id, status, outgoing}` для очікуваної або прийнятої дружби. |
| POST /api/friendships | `{user_id}` → `{status: "pending"}`. |
| PATCH /api/friendships/{user_id} | `{action: "accept"\|"reject"\|"withdraw"}` → `{status}`. |
| DELETE /api/friendships/{user_id} | Видалення прийнятої дружби, 204. |
| GET /api/me/favorites | Доступні картки `{id, title, starts_at}`. |
| PUT /api/me/favorites/{activity_id} · DELETE /api/me/favorites/{activity_id} | Порожнє тіло, 204. Додавання вимагає доступу до активності. |
| PUT /api/activities/{id}/invitations/{user_id} · DELETE /api/activities/{id}/invitations/{user_id} | Дія організатора, порожнє тіло, 204. |
| GET /api/users/{id} | Дозволена проєкція `{id, name, bio, age, district_id}`, вік і район можуть бути null. |
| GET /api/recommendations/users | Рекомендації `{id, name, common_interests, match_percent}`. |
| GET /api/activities з `sort=distance` | Потрібні `lat`, `lon`, `radius_km`. Видача `{id, title, starts_at, distance_km}` лише для доступних точних локацій. |

Майбутній HTTP-адаптер має віддавати 404 для відсутньої або недоступної цілі, 409 для конфлікту переходу і 422 для хибних параметрів. Виконавець дії визначається на сервері з автентифікованого запиту.