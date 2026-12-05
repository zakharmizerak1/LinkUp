# Технічне завдання LinkUp (навчальна версія)

Тема курсової роботи з дисципліни «Бази даних»: «Вебзастосунок для пошуку користувачів для спільних активностей за заданими критеріями». Повні вимоги попередньої версії (FR-001–FR-048) збережено в тегах `v0.9.0-functional` і `v0.9.1-urban-design`; цей документ — скорочений обсяг навчальної версії (рішення Р10).

## Функціональні вимоги

| № | Вимога | Таблиці / об'єкти БД |
| --- | --- | --- |
| FR-01 | Реєстрація за email і паролем з ім'ям, датою народження (від 16 років) і районом | `users` |
| FR-02 | Вхід, вихід, сесія в HttpOnly cookie; обмеження 5 невдалих спроб за 15 хвилин | `sessions`, `login_attempts` |
| FR-03 | Профіль: ім'я, дата народження, район, «про себе», до 20 інтересів, аватар; зміна пароля завершує інші сесії | `users`, `user_interests` |
| FR-04 | Створення, редагування й видалення плану: назва, опис, категорія, район, місце, необов'язкова точка на карті, час, кількість учасників 2–50 | `activities` |
| FR-05 | Пошук майбутніх відкритих планів за назвою, категорією, районом і датою (за київським часом), з пагінацією | `activities`, `v_activity_capacity` |
| FR-06 | Карта Leaflet/OpenStreetMap: точне місце для організатора й прийнятих учасників, центр району для інших | `activities`, `districts` |
| FR-07 | Заявка на участь з повідомленням; скасування власної заявки; повторна заявка після скасування | `join_requests` |
| FR-08 | Організатор приймає або відхиляє заявку; останнє вільне місце не можна видати двом людям одночасно | `join_requests`, блокування `FOR UPDATE` |
| FR-09 | Завершення плану після його початку; заявки, що чекали рішення, скасовуються | `activities`, `join_requests` |
| FR-10 | Пошук людей за віком, районом та інтересами, сортування за відсотком збігу інтересів | `users`, `user_interests`, `v_user_match` |
| FR-11 | Публічний профіль людини: ім'я, вік, район, «про себе», інтереси, відкриті плани, стан дружби | `users`, `friendships` |
| FR-12 | Дружба: запит, прийняття, відхилення, скасування, видалення | `friendships`, `notifications` |
| FR-13 | Особисті повідомлення лише між друзями; позначка прочитання | `messages` |
| FR-14 | Сповіщення про заявки (створює тригер у БД) і про дружбу; лічильник непрочитаного | `notifications`, тригер `join_requests_notify` (функція `notify_on_request()`) |
| FR-15 | Адміністратор: статистика, пошук і блокування користувачів, видалення планів, довідники категорій та інтересів | `v_admin_stats`, `users`, `activities`, `categories`, `interests` |

## Нефункціональні вимоги

- **СУБД:** PostgreSQL 17; схема в `db/schema.sql`, обмеження цілісності на рівні БД (PK, FK, UNIQUE, CHECK, NOT NULL).
- **Приватність:** іншим показується вік, а не дата народження; email, пароль, службові дані й особисті повідомлення не публічні; точне місце — лише для учасників.
- **Безпека:** паролі Argon2id; у БД зберігається лише SHA-256 токена сесії; CSRF-токен і перевірка Origin; параметризовані запити; сувора CSP; застосунок працює під роллю БД з мінімальними правами (`db/grants.sql`) і без прав на зміну схеми.
- **Інтерфейс:** українська мова, адаптивність від 320 px, світла й темна теми, клавіатурна доступність, контраст WCAG AA.

## Матриця доступу

| Дія | Гість | Користувач | Організатор плану | Адміністратор |
| --- | --- | --- | --- | --- |
| Переглядати плани | Так | Так | Так | Так |
| Бачити імена прийнятих учасників | Ні | Так | Так | Так |
| Бачити точне місце й точку на карті | Ні | Лише якщо прийнятий | Так | Лише якщо прийнятий |
| Подавати заявку | Ні | Так | Ні (власний план) | Так |
| Приймати й відхиляти заявки | Ні | Ні | Так | Ні |
| Шукати людей, дружити, писати друзям | Ні | Так | Так | Так |
| Блокувати користувачів, видаляти будь-які плани, керувати довідниками | Ні | Ні | Ні | Так |

## Перевірка вимог (05.12.2026, гілка `fix/academic-final`)

PASS ставиться лише за наявності автоматичного тесту на PostgreSQL та/або перевірки в браузері (Playwright, одноразова БД `linkup_e2e`). Подробиці — [TESTING.md](TESTING.md).

| № | Статус | Докази |
| --- | --- | --- |
| FR-01 | PASS | `test_register_creates_session_and_hides_password`, `test_register_validates_age_and_password`, `test_register_requires_district`, `test_duplicate_email_is_rejected`; браузер: без району форма не відправляється, з районом — перехід у профіль, `district_id` збережено |
| FR-02 | PASS | `test_session_cookie_is_http_only`, `test_wrong_password_and_rate_limit`, `test_parallel_wrong_logins_respect_the_limit` (10 паралельних → 5 × 401, 5 × 429), `test_logout_ends_session`, `test_unknown_email_gives_same_error` |
| FR-03 | PASS | `test_update_profile_with_interests`, `test_unknown_interest_is_rejected_by_foreign_key`, `test_password_change_ends_other_sessions`, 5 тестів аватара; браузер: сторінка профілю без помилок. Завантаження аватара через інтерфейс у цьому прогоні не натискалося — перевірено API-тестами |
| FR-04 | PASS | `test_create_and_read_activity`, `test_activity_in_the_past_is_rejected`, `test_unknown_category_is_rejected_by_foreign_key`, `test_only_host_can_change_activity`, `test_cannot_shrink_below_accepted`. Форма створення плану в цьому прогоні не заповнювалась у браузері (перевірена в пакеті 5) |
| FR-05 | PASS | `test_search_filters`, `test_search_hides_completed_and_past`, `test_search_text_is_not_a_pattern`; браузер: фільтр за районом повертає лише плани цього району |
| FR-06 | PASS | браузер, 390 і 1280 px, гість і користувач: Leaflet завантажився, 6 маркерів, тайли OSM 200, 0 порушень CSP, без горизонтальної прокрутки; гість отримує `point.exact = false` і `location = null` (на сторінці плану — коло району, а не маркер); організатор — `exact = true` і адресу; `test_guest_sees_district_center_not_exact_place`, `test_request_flow_and_location_privacy` |
| FR-07 | PASS | `test_request_rules`, `test_cancel_and_apply_again`, `test_rejected_user_cannot_reapply`; браузер: на плані, що вже почався, немає кнопок «Прийняти/Відхилити/Скасувати», на майбутньому — «Скасувати заявку» є |
| FR-08 | PASS | `test_only_host_decides`, `test_no_accept_over_capacity`, `test_last_place_is_given_only_once` (два потоки), `test_row_lock_blocks_second_transaction` |
| FR-09 | PASS | `test_complete_only_after_start` (завершення лише після початку; `pending` → `cancelled`); браузер: кнопка «Позначити завершеним» на плані, що почався |
| FR-10 | PASS | `test_search_by_interest_sorted_by_match`, `test_search_by_age_and_district`, `test_match_view_uses_jaccard_percent`, `test_blocked_people_are_hidden_from_search`; SQL: ручний Жаккар (`demo.sql` 5.2) збігається з `v_user_match` (5.3) |
| FR-11 | PASS | `test_public_profile_hides_private_fields`, `test_search_requires_login`; браузер: `/people/3` |
| FR-12 | PASS | `test_friend_request_flow`, `test_parallel_friend_accept_creates_one_notification` |
| FR-13 | PASS | `test_messages_only_between_friends` (GET не змінює БД), `test_read_marker_covers_only_seen_messages`, `test_mark_read_needs_csrf_token`, `test_dialog_is_private`, `test_message_validation`; браузер: `GET` + `POST …/read {up_to_id}`, лічильник 1 → 0, після обриву мережі розмова лишається й відновлюється |
| FR-14 | PASS | `test_trigger_notifies_host_about_new_request_and_applicant_about_decision`, `test_trigger_notification_reaches_host_and_member`, `test_mark_notifications_read`; SQL: `demo.sql` розділ 6 |
| FR-15 | PASS | `test_admin_routes_need_admin_role`, `test_admin_stats_and_users`, `test_admin_blocks_user_and_ends_sessions`, `test_admin_catalog`, `test_admin_deletes_activity`; браузер: статистика, блокування (вхід → 403), розблокування, нова категорія, не-адмін → 403 |
