# API LinkUp

46 маршрутів JSON під `/api` і `GET /api/health`. Інтерактивна документація Swagger — http://127.0.0.1:8780/docs (лише локально; на хостингу вимкнена змінною `LINKUP_API_DOCS=0`).

**Правила для всіх запитів.** Сесія — cookie `linkup_session`. Запити, що змінюють дані (`POST`, `PUT`, `PATCH`, `DELETE`), проходять перевірку `Origin` або `Referer`. Для операцій із сесійною залежністю та чинною сесією потрібен ще й `X-CSRF-Token` із відповіді входу або `GET /api/auth/session`. Помилки — `{"detail": "текст"}`; помилки полів (422) — ще й `{"fields": {"поле": "текст"}}`. Час — ISO 8601 в UTC. Списки з пагінацією — `{items, has_more}` з параметрами `offset` і `limit`. Тіло запиту — до 64 КБ (аватар — до 5 МБ), інакше 413; з однієї IP-адреси — до 60 змін за хвилину й 5 реєстрацій за годину, для всього сайту — до 30 реєстрацій за годину, інакше 429.

Доступ: **Г** — гість, **К** — увійшов користувач, **О** — організатор плану, **А** — адміністратор.

| Метод і шлях | Доступ | Що робить |
| --- | --- | --- |
| `GET /api/health` | Г | перевірка роботи й з'єднання з БД (Docker, healthcheck хостингу) |
| **Вхід** | | |
| `GET /api/auth/session` | Г | поточна сесія: `{user, csrf_token}` або `{"user": null, "csrf_token": null}` |
| `GET /api/auth/registration` | Г | `{invite_required}` — чи потрібен код запрошення |
| `POST /api/auth/register` | Г | реєстрація `{email, password, name, birth_date, district_id}` (усі поля обов'язкові; `invite_code` — якщо на сервері задано `LINKUP_INVITE_CODE`) і вхід |
| `POST /api/auth/login` | Г | вхід `{email, password}`; 429 після 5 невдалих спроб з однієї IP-адреси або 20 з будь-яких за 15 хвилин |
| `POST /api/auth/logout` | К | вихід, сесія видаляється |
| **Довідники** | | |
| `GET /api/categories`, `/api/interests`, `/api/districts` | Г | списки для фільтрів і форм |
| **Мій профіль** | | |
| `GET /api/me` | К | власний профіль, разом з email і датою народження |
| `PUT /api/me` | К | ім'я, дата народження, район, «про себе», `interest_ids` (до 20) |
| `PUT /api/me/password` | К | `{current_password, new_password}`; інші сесії завершуються |
| `POST /api/me/avatar`, `DELETE /api/me/avatar` | К | завантажити (тіло — файл) або видалити аватар |
| **Люди** | | |
| `GET /api/users` | К | пошук: `min_age`, `max_age`, `district_id`, `interest_id` (кілька); сортування за `match_percent` |
| `GET /api/users/{id}` | К | публічний профіль: ім'я, вік, район, інтереси, відкриті плани, `friendship` |
| `GET /api/users/{id}/avatar` | Г | зображення аватара |
| **Плани** | | |
| `GET /api/activities` | Г | пошук майбутніх відкритих: `q`, `category_id`, `district_id`, `date_from`, `date_to` |
| `GET /api/activities/{id}` | Г | деталі; `location` і точна точка — лише О і прийнятим, учасники — лише К |
| `POST /api/activities` | К | створити план |
| `PUT /api/activities/{id}` | О | змінити план (не менше місць, ніж уже прийнято) |
| `DELETE /api/activities/{id}` | О | видалити план |
| `POST /api/activities/{id}/complete` | О | завершити після початку; `pending`-заявки скасовуються |
| `GET /api/my/activities` | К | `{hosting, joined}` |
| **Заявки** | | |
| `POST /api/activities/{id}/requests` | К | подати заявку `{message}` |
| `DELETE /api/activities/{id}/requests/mine` | К | скасувати власну заявку або участь |
| `GET /api/activities/{id}/requests` | О | заявки на план |
| `PATCH /api/requests/{id}` | О | `{status: "accepted" \| "rejected"}` — атомарно з блокуванням плану |
| **Друзі** | | |
| `GET /api/friends` | К | `{friends, incoming, outgoing}` |
| `POST /api/friends` | К | запит дружби `{user_id}` |
| `POST /api/friends/{user_id}/accept` | К | прийняти вхідний запит |
| `DELETE /api/friends/{user_id}` | К | відхилити, скасувати або видалити дружбу |
| **Повідомлення** | | |
| `GET /api/messages` | К | діалоги з останнім повідомленням і кількістю непрочитаних |
| `GET /api/messages/{user_id}` | К | останні 100 повідомлень діалогу; **нічого не змінює** в БД |
| `POST /api/messages/{user_id}/read` | К | `{up_to_id}` — позначити прочитаними вхідні від `user_id` з id ≤ `up_to_id` (те, що вже показано на екрані); 204 |
| `POST /api/messages/{user_id}` | К | надіслати `{body}` — лише другу |
| **Сповіщення** | | |
| `GET /api/notifications` | К | останні сповіщення |
| `POST /api/notifications/read` | К | позначити всі прочитаними |
| `GET /api/notifications/unread` | К | `{notifications, messages}` — лічильники для шапки |
| **Адмінпанель** | | |
| `GET /api/admin/stats` | А | рядок `v_admin_stats` |
| `GET /api/admin/users?q=` | А | пошук користувачів |
| `PATCH /api/admin/users/{id}` | А | `{is_blocked}`; блокування завершує сесії |
| `GET /api/admin/activities`, `DELETE /api/admin/activities/{id}` | А | список і видалення будь-якого плану |
| `POST /api/admin/{categories\|interests}` | А | додати запис довідника `{name}` |
| `PATCH`, `DELETE /api/admin/{categories\|interests}/{id}` | А | перейменувати або видалити (якщо не використовується) |

## Рішення щодо заявки

У таблиці вище `{id}` позначає ідентифікатор відповідного ресурсу. Наприклад, організатор надсилає `PATCH /api/requests/17` з JSON `{"status":"accepted"}` і даними чинної сесії. Якщо план відкритий і ще не почався, заявка очікує рішення і місце є, відповідь має код 200 і тіло `{"id":17,"status":"accepted"}`. Це приклад за `backend/routers/requests.py`, ідентифікатор умовний.

Сервер блокує рядок активності, перевіряє організатора, повторно читає заявку та перевіряє місткість. Для іншого користувача відповідь має код 403, для вже розглянутої заявки або браку місць – 409. У деталях плану гість отримує `"location": null`. Точну адресу бачать організатор і прийняті учасники.
