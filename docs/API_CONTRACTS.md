# Контракти API LinkUp

Нижче наведено чинні JSON-маршрути FastAPI. Ідентифікатори у прикладах умовні. Браузер авторизується HttpOnly-cookie серверної сесії, а кожен POST, PUT, PATCH і DELETE додатково несе заголовок `X-CSRF-Token` з cookie CSRF і перевіряється за `Origin` або `Referer` (ADR-008, розділ «Сесії, CSRF і ліміти»). Клієнти поза браузером передають той самий непрозорий токен як `Authorization: Bearer <token>`; такі запити не потребують CSRF. JSON передається як `Content-Type: application/json`. До публічних маршрутів можна звертатись анонімно. Формат помилки — `{"detail":"Недостатньо прав"}`, для 422 від валідатора відповідь має вигляд `{"detail":"Перевір поля форми","fields":{"password":"Значення закоротке"}}`. Значення з запиту не повертаються. Інші помилки можуть містити тільки `detail`. Клієнт не має залежати від тексту повідомлення. Успішний 204 не містить JSON.

## Реалізовані маршрути

| Метод і URL | Доступ | Параметри | Тіло | Успіх | Помилки | Приклад запиту |
| --- | --- | --- | --- | --- | --- | --- |
| `GET /api/health` | Будь-хто | — | — | 200 Health | — | `GET /api/health` |
| `POST /api/auth/register` | Будь-хто | — | RegisterIn | 202 нейтральна відповідь (без сесії) | 400 interest_id; 422 валідація; 429 ліміт | `POST /api/auth/register` |
| `POST /api/auth/login` | Будь-хто | — | LoginIn | 200 Auth | 401 дані входу; 422 валідація; 429 ліміт | `POST /api/auth/login` |
| `POST /api/auth/logout` | Власник сесії | — | — | 200 Health; відкликає поточну сесію й очищає cookie | 401 авторизація; 403 CSRF | `POST /api/auth/logout` |
| `POST /api/auth/logout-all` | Власник сесії | — | — | 200 Health; відкликає всі сесії користувача | 401 авторизація; 403 CSRF | `POST /api/auth/logout-all` |
| `GET /api/auth/session` | Будь-хто | — | — | 200 Session; гість отримує `authenticated:false` без 401; оновлює CSRF-cookie | — | `GET /api/auth/session` |
| `POST /api/me/password` | Власник сесії | — | PasswordIn | 200 Health; відкликає інші сесії, для cookie-клієнта видає нову | 400 поточний пароль; 401 авторизація; 403 CSRF; 422 валідація або той самий пароль; 429 ліміт | `POST /api/me/password` |
| `GET /api/me` | Власник сесії | — | — | 200 User + OwnerProfile | 401 авторизація | `GET /api/me` |
| `PUT /api/me` | Власник токена | — | ProfileIn | 200 User | 400 interest_id; 401 авторизація; 422 валідація | `PUT /api/me` |
| `GET /api/users/{user_id}` | Авторизований користувач | user_id: int | — | 200 ProfileCard | 401 авторизація; 404 недоступний профіль; 422 параметр | `GET /api/users/2` |
| `GET /api/categories` | Будь-хто | — | — | 200 Lookup[] | — | `GET /api/categories` |
| `GET /api/interests` | Будь-хто | — | — | 200 Lookup[] | — | `GET /api/interests` |
| `GET /api/districts` | Будь-хто | — | — | 200 Lookup[] | — | `GET /api/districts` |
| `GET /api/activities` | Будь-хто, токен додає власний стан заявки | city, category_id, category_ids, from_date, to_date, q, spots, max_budget, sort, lat, lon, radius_km, параметри сторінки | — | 200 Activity[] або Page<Activity> | 422 фільтр | `GET /api/activities?category_ids=2&category_ids=3&spots=true` |
| `POST /api/activities` | Користувач | — | ActivityIn | 201 Activity з requests | 400 категорія, район або дата; 401 авторизація; 422 валідація | `POST /api/activities` |
| `GET /api/activities/{activity_id}` | Публічна доступна всім з урахуванням блокування. Приватна доступна організатору, активним прийнятим учасникам і чинним запрошеним. Скасована доступна організатору та активним прийнятим учасникам | activity_id: int | — | 200 Activity, з requests для організатора | 404 активність; 422 параметр | `GET /api/activities/12` |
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
  "ProfileCard": {"id":2,"name":"Олена","bio":"","age":null,"district_id":null},
  "Lookup": {"id":2,"name":"Прогулянки"},
  "Activity": {
    "id":12,"title":"Вечірня прогулянка","description":"","category":{"id":2,"name":"Прогулянки"},
    "city":"Львів","location":"Центр","starts_at":"2027-01-20T16:00:00Z","max_participants":4,
    "participant_count":1,"spots_left":3,"host":{"id":2,"name":"Олена","city":"Львів"},
    "my_request_status":null,"my_request_id":null,"details_visible":true,"status":"open","visibility":"public","district_id":null,"budget":0,"latitude":49.84,"longitude":24.03,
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

`RequestHistory` має поля `id`, `status`, `message`, `created_at`, `activity` (повний Activity без requests). `Chat` має `conversation_id`, `activity` (Activity без requests або null за правилами блокування), `last_message` (null або `{"body":"До зустрічі!","created_at":"2027-01-19T16:15:00Z","sender_id":2}`). Позначення `[]` означає масив відповідних об’єктів. Учасники мають `role` host чи participant, `status` активності — open, completed, cancelled. `requests` додається лише на зазначених маршрутах.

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

Перелічені маршрути реалізовані в інтеграційній гілці. Усі вимагають автентифікації, крім довідника цілей. Для cookie-сесій діють чинні заголовки CSRF. Для списків використовуються `offset`, `limit` і відповідь `{items, next_offset}`.

| Метод і шлях | Вхід і відповідь |
| --- | --- |
| GET /api/me/profile | 200 `OwnerProfile`. |
| PUT /api/me/profile | Повна заміна полів `ProfileUpdate`, 200 `OwnerProfile`. |
| PUT /api/me/onboarding | `ProfileUpdate` з обов’язковою датою народження, 200 `OwnerProfile` зі станом `onboarding_completed: true`. |
| GET /api/goals | Публічний довідник `[{id, name}]`. Категорії та інтереси — чинні `GET /api/categories` і `GET /api/interests`. |
| GET /api/users | `q`, `age_min`, `age_max`, `district_id`, повторювані `interest_ids`, `goal_ids`, `category_ids`, `group_size`, `at_time` у місцевому часі, `budget`, `activity_format`, параметри сторінки. 200 `Page<ProfileCard>`. |
| GET /api/me/blocks | Список `{user_id, created_at}` для власних блокувань. |
| PUT /api/me/blocks/{user_id} · DELETE /api/me/blocks/{user_id} | Порожнє тіло, 204. Повтор ідемпотентний, самоблокування — 422. |
| GET /api/friendships | Список `{user_id, status, outgoing}` для очікуваної або прийнятої дружби. |
| POST /api/friendships | `{user_id}` → `{status: "pending"}`. |
| PATCH /api/friendships/{user_id} | `{action: "accept"\|"reject"\|"withdraw"}` → `{status}`. |
| DELETE /api/friendships/{user_id} | Видалення прийнятої дружби, 204. |
| GET /api/me/favorites | Доступні картки `{id, title, starts_at}`. |
| PUT /api/me/favorites/{activity_id} · DELETE /api/me/favorites/{activity_id} | Порожнє тіло, 204. Додавання вимагає доступу до активності. |
| GET /api/activities/{id}/invitations | Лише організатор. 200 `Page<{user_id,created_at}>` чинних запрошень, 404 для решти. |
| PUT /api/activities/{id}/invitations/{user_id} · DELETE /api/activities/{id}/invitations/{user_id} | Дія організатора, порожнє тіло, 204. |
| GET /api/users/{id} | Дозволена проєкція `{id, name, bio, age, district_id}`, вік і район можуть бути null. |
| GET /api/recommendations/users | Рекомендації `{id, name, common_interests, match_percent}`. |
| GET /api/activities з координатами | Потрібні разом `lat`, `lon`, `radius_km`. 200 `Page<Activity>` з додатковим числом `distance_km` лише для доступних точних локацій. `sort=distance` сортує за відстанню, часом, ID. Інакше за часом та ID. |
| GET /api/chats/direct | 200 `Page<{conversation_id,user_id,name}>` для чинних друзів. |
| POST /api/chats/direct | `{user_id}` → 200 `{conversation_id,user_id}`. Ідемпотентно відкриває чат між друзями. |
| GET /api/chats/direct/{id}/messages | `limit` 1–200, типово 100. 200 список останніх повідомлень у хронологічному порядку. |
| POST /api/chats/direct/{id}/messages | `{body}` 1–2000 символів після перевірки, 201 `{id,body,created_at,sender:{id,name}}`. |

`ProfileUpdate` приймає `name` (обов’язкове), `bio`, `birth_date` (YYYY-MM-DD), `gender`, `photo_key`, масиви `interest_ids`, `goal_ids`, `preferred_category_ids`, об’єкти `preferences` і `visibility`. У `preferences` доступні `district_id`, `age_min`, `age_max`, `group_min`, `group_max`, `time_from`, `time_to`, `budget_max`, `activity_format`. У `visibility` доступні булеві `show_age`, `show_gender`, `show_district`, `show_interests`, `show_goals`, `show_preferences`, `show_history`, `show_photos`. Типово ввімкнено `show_interests`. `OwnerProfile` додає `onboarding_completed` і повертає всі поля власнику. Грошові значення вподобань серіалізуються числами. `gender` приймає `female`, `male`, `other` або null. `activity_format` для активностей, уподобань і пошуку приймає `offline`, `online`, `mixed` або null. Нові записи використовують ці коди, історичні значення в БД зберігаються. Поточна картка іншого користувача містить тільки ім’я, опис, дозволені вік і район та ID. Інтереси беруть участь у пошуку й рекомендаціях лише за відповідного прапорця.

`ActivityIn` приймає `visibility` зі значеннями `public` або `private`. Для створення типове `public`, редагування без параметра зберігає чинне значення. Запрошення не займає місця й не відкриває геопошук або груповий чат. Групові маршрути лишаються під `/api/chats/{id}/messages`. У спільному груповому чаті приховуються повідомлення між заблокованими сторонами. Щоб включити чат без доступної картки після блокування організатора, запитай `GET /api/chats?include_restricted=true`. У такому записі `activity: null`. Старі клієнти отримують лише записи з карткою. Особисті й групові ID належать різним просторам маршрутів. Розблокування не відновлює дружбу або запрошення.

Помилки містять локалізований `detail` і машинний `code`. Основні коди — `auth_required` (401), `forbidden` (403), `not_found` (404), `conflict` (409), `validation_error` або `self_action` (422), `rate_limited` (429). Помилки полів містять `fields` з ключами на кшталт `birth_date`, `preferences.age_max`. Коди CSRF лишаються `csrf_origin` та `csrf_token`. Приклади: `PUT /api/me/onboarding` з `{"name":"Олена","birth_date":"2000-01-01","interest_ids":[1]}`, `POST /api/chats/direct` з `{"user_id":7}` → `{"conversation_id":3,"user_id":7}`. Опорні координати вилучаються з журналу доступу Uvicorn. Для окремого reverse proxy потрібне відповідне налаштування його журналу. Чинна політика браузера забороняє автоматичний доступ до геолокації. Сервер приймає координати, які користувач задає вручну.

## Сповіщення, відгуки, скарги та модерація

Усі маршрути вимагають сесію. Префікс `/api/admin` вимагає роль адміністратора. Списки повертають `{items,next_offset}` з `offset` і `limit` 1–50. Для змінювальних cookie-запитів діють чинні вимоги CSRF.

| Метод і шлях | Параметри та результат |
| --- | --- |
| GET /api/notifications | `unread=true` фільтрує непрочитані, типово повертаються всі дозволені. Елемент має `event_id,kind,actor_id,activity_id,group_message_id,direct_message_id,review_id,conversation_id,created_at,read_at`. Приватні посилання відсутні або null. |
| PATCH /api/notifications/{event_id} | `{"read":true}` → 204. Для чужого або недоступного сповіщення — 404. |
| GET /api/me/unread | 200 `{notifications,messages,group_messages,direct_messages}`. `messages` є сумою двох лічильників чатів. |
| PUT /api/chats/{kind}/{id}/read | `kind=group` або `direct`, `{"through_id":17}` → 204. Повідомлення має належати цьому доступному чату. |
| POST /api/activities/{id}/reviews | `{"subject_id":7,"rating":5,"body":"Добра зустріч"}` → 201 Review. Текст необов’язковий, до 1000 символів. |
| GET /api/users/{id}/reviews | 200 Page<Review> лише для доступного профілю й дозволених джерел. Деталі профілю `GET /api/users/{id}` додають `review_count` і `average_rating` (null, якщо оцінок немає). |
| POST /api/reports | `{"target_activity_id":9,"reason":"Причина"}` → 201 Report. Можна передати `target_user_id` замість `target_activity_id`. Причина 1–500 символів. |
| GET /api/me/reports | 200 Page<Report> власних скарг. |
| GET /api/admin/reports | 200 Page<Report>, опційний `status`. |
| PATCH /api/admin/reports/{id} | `{"status":"in_review","reason":"Взято в роботу"}` → 200 `{id,status}`; далі можливий `resolved` або `dismissed`. |
| GET /api/admin/reviews | 200 Page<Review> для публічних активностей, опційно `hidden=true/false`. |
| PATCH /api/admin/reviews/{id} | `{"hidden":true,"reason":"Причина"}` → 204. Може відновити через `hidden:false`. |
| PATCH /api/admin/activities/{id}/visibility | Такий самий формат → 204 для публічної активності. Ховає або відновлює картку, зберігає історію. |
| GET /api/admin/moderation-decisions | 200 Page з `id,actor_id,report_id,review_id,activity_id,action,reason,created_at`. Старі скасування доступні через `/api/admin/actions`. |
| GET /api/admin/statistics | 200 `{users,activities,completed_activities,registrations,categories,interests,reports}`. Рядки `registrations` мають `{day,count}` (до 30 дат UTC), `categories` — `{id,name,activities,completed}`, `interests` — `{id,name,users}` (до 20). `reports` містить кількість за наявними статусами. |

Review має `id,activity_id,author_id,subject_id,rating,body,created_at,hidden_at`. Report має `id,author_id,target_user_id,target_activity_id,reason,status,created_at`. Помилки зберігають `detail` і `code`. Конфлікти відгуку й скарги використовують `duplicate_review`, `review_not_eligible` і `duplicate_report`. Самооцінювання повертає 422 `self_action`. Для видимих групових подій блокування приховує заборонені ідентифікатори та повідомлення.

## Доповнення 02.12.2026: історія, стрічка, блокування акаунтів і довідники

| Метод і шлях | Доступ | Вхід і відповідь |
| --- | --- | --- |
| GET /api/users/{id}/activities | Сесія | FR-012. `limit` 1–50, `offset`. 200 `Page<Activity>` завершених планів, де людина була організатором або підтвердженим учасником. Власник бачить свою історію завжди; інші — лише якщо профіль видимий (завершена анкета, без блокування) і ввімкнено `show_history`, інакше 404. Картки — звичайна проєкція H-01. |
| GET /api/recommendations/activities | Сесія | FR-026. `limit`, `offset`. 200 `Page<Activity>`: доступні майбутні відкриті плани з улюблених категорій або від організаторів зі спільними інтересами; без власних і тих, куди вже подано заявку. Улюблені категорії — першими. |
| GET /api/users | Сесія | Додатково `min_match` 1–100 (FR-025): лише люди з 100 × \|A ∩ B\| / \|A ∪ B\| ≥ значення за інтересами, видимими (`show_interests`). |
| GET /api/activities | Будь-хто | `sort=budget` (FR-020): спершу дешевші, без бюджету — в кінці, далі за часом і ID. |
| PATCH /api/admin/users/{id}/status | Адміністратор | FR-044 / AUTH-12. `{"status":"suspended"\|"active","reason":"…"}` → 200 `{id,status}`. Блокування відкликає всі сесії. 422 `self_action` для себе, 409 для адміністратора чи того самого статусу, 404 для відсутнього. |
| GET /api/admin/account-actions | Адміністратор | 200 `Page<{id,actor_id,user_id,action,reason,created_at}>`, `action` — `suspend` або `restore`. |
| GET /api/admin/catalog | Адміністратор | FR-045. 200 `{categories:[{id,name,archived}], interests:[…]}` разом з архівними. |
| POST /api/admin/catalog/{categories\|interests} | Адміністратор | `{"name":"…"}` 2–80 символів → 201; 409 для наявної назви. |
| PATCH /api/admin/catalog/{categories\|interests}/{id} | Адміністратор | `{"name"?, "archived"?}` → 200. Архівне значення зникає з публічних довідників і нових виборів, старі звʼязки зберігаються. |

**Вхід заблокованого акаунта.** `POST /api/auth/login` з правильним паролем для `suspended` повертає 403 `code: account_suspended`; з неправильним — звичайний 401, тож статус не розкривається без пароля. Чинна сесія заблокованого акаунта не автентифікується.

**Довірений пристрій.** Успішні вхід і реєстрація ставлять HttpOnly-cookie `linkup_device` (production — `__Host-linkup_device`) на 180 днів. Браузер із нею не підпадає під загальний ліміт невдалих входів на email; ліміти на пару email+IP та IP діють для всіх.

**Межа списків.** Сумісний режим без параметрів сторінки (`/api/activities`, `/api/my/*`, `/api/chats`) повертає не більше 200 записів. Повні списки — через `paginate=true` або `limit`/`offset`.

**Прямі адреси.** `GET /activities/{id}` з некоректним ID повертає HTML-оболонку зі статусом 404 (сторінка «не знайдено»), а не JSON 422.

## Доповнення 03.12.2026: email, паролі, фото, карта, історія пошуку

### Підтвердження email і відновлення пароля (FR-004, FR-006, Q02, SEC-007)

| Маршрут | Доступ | Тіло | Успіх | Помилки |
| --- | --- | --- | --- | --- |
| `POST /api/auth/register` | Будь-хто | RegisterIn | 202 `{status:"accepted", detail}` — однаково для нової й зайнятої адреси | 400 interest_id; 422; 429 |
| `POST /api/auth/login` | Будь-хто | email, password | 200 сесія | 401; 403 `email_unverified`; 403 `account_suspended`; 429 |
| `POST /api/auth/verification` | Будь-хто | `{email}` | 202 нейтральна | 422; 429 |
| `POST /api/auth/verify-email` | Будь-хто | `{token}` | 200 | 400 `invalid_token`; 429 |
| `POST /api/auth/password-reset` | Будь-хто | `{email}` | 202 нейтральна | 422; 429 |
| `POST /api/auth/password-reset/confirm` | Будь-хто | `{token, password}` | 200; усі сесії й відкриті токени відкликано, власнику — лист «пароль змінено» | 400 `invalid_token`; 422; 429 |

- Токен: `secrets.token_urlsafe(32)`, у БД лише SHA-256 (`account_tokens.kind` = `verify` | `reset`), TTL 24 год / 30 хв, використання атомарне (`UPDATE … RETURNING`). Посилання передає токен у фрагменті `#token=`, тож він не потрапляє в журнали сервера й Referer; frontend одразу прибирає фрагмент з адреси.
- Повторна реєстрація зайнятої адреси не змінює пароль; власнику йде лист «акаунт уже існує» з посиланням на відновлення.
- Ліміти: `recovery_ip` 10/год (видимий 429), `mail_email` 3/год (тихий — відповідь та сама), `token_ip` 30/год.
- Пошта: `LINKUP_MAIL_BACKEND` = `smtp` | `console` | `memory`; production вимагає `smtp`, `LINKUP_SMTP_HOST` і `LINKUP_PUBLIC_URL`. Локально — Mailpit (`127.0.0.1:8025`).

### Фото профілю (FR-014, Q03)

| Маршрут | Доступ | Успіх | Помилки |
| --- | --- | --- | --- |
| `GET /api/me/photos` | Власник | 200 `{avatar, gallery[], limit:5}` | 401 |
| `POST /api/me/photos/avatar` | Власник, сире тіло `image/*` | 201 (заміна аватара) | 413; 415; 422 `photo_rejected`; 429 |
| `POST /api/me/photos` | Власник | 201 | 409 `photo_limit`; 413; 415; 422; 429 |
| `PUT /api/me/photos/order` | Власник | 200, `{ids}` — повна перестановка галереї | 422 |
| `DELETE /api/me/photos/{id}` | Власник | 204 | 404 |
| `GET /api/users/{id}/photos` | Хто бачить профіль | 200; галерея лише за `show_photos` | 404 (блокування, прихований профіль) |
| `GET /api/photos/{id}?size=thumb\|full` | Хто бачить профіль | 200 `image/webp`, `Cache-Control: private, no-cache`, ETag, `CSP: default-src 'none'; sandbox` | 404 |

Обробка: реальний формат за вмістом (JPEG/PNG/WebP, без анімації), 8 МіБ, 200–8000 px, ≤40 Мпікс; поворот за EXIF, перемалювання на новому полотні, WebP 1280 px і мініатюра 320×320. EXIF/GPS не зберігаються. Ключі файлів генерує сервер.

### Карта (FR-029) і пошук за місцем (FR-019)

- `GET /api/map/config` → `{tiles: {url, attribution, attribution_url, max_zoom} | null, private_max_zoom: 16}`. `LINKUP_MAP_TILE_URL` (https-шаблон з `{z}/{x}/{y}`, порожньо — OSM, `off` — без підкладки), `LINKUP_MAP_ATTRIBUTION`, `LINKUP_MAP_ATTRIBUTION_URL`.
- `GET /api/districts` додає `center_lat`, `center_lon` (публічні приблизні центри районів).
- `GET /api/activities`: новий `district_id`; `q` шукає в назві, описі, місті й назві району (без урахування регістру, також кирилиці), але ніколи в `location`. У радіусному пошуку стороннім відстань рахується до центру району (`distance_approximate: true`, крок 0,5 км), учасникам — до точної точки (0,1 км).

### Історія пошуку (FR-022)

| Маршрут | Успіх | Примітка |
| --- | --- | --- |
| `GET /api/me/search-history?kind=people\|activities` | 200 `{enabled, limit:20, items[]}` | |
| `POST /api/me/search-history` `{kind, params}` | 201 запис; 204 якщо вимкнено або нічого не лишилось після фільтра | 429 `search_history_minute` 30/хв |
| `DELETE /api/me/search-history/{id}` | 204 | 404 для чужого запису |
| `DELETE /api/me/search-history?kind=` | 204 | |
| `PUT /api/me/search-history/settings` `{enabled}` | 200 | вимкнення видаляє всю історію |

Критерії проходять білий список (`lat`, `lon`, `limit`, `offset`, токени й довільні ключі відкидаються) і зберігаються канонічним JSON; повторний пошук оновлює час запису.
