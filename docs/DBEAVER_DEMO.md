# Демонстрація бази даних у DBeaver

Покрокова інструкція на 10–15 хвилин. Усі запити — у файлі [`db/demo.sql`](../db/demo.sql), номери розділів нижче збігаються з номерами в ньому. Скрипт не змінює даних: команди запису стоять між `BEGIN` і `ROLLBACK`.

> Інструкцію перевірено виконанням `demo.sql` через `psql` (див. [TESTING.md](TESTING.md)). У самому DBeaver її треба один раз пройти вручну перед захистом — у таблиці в кінці є місце для позначок.

## 0. Підготовка (один раз)

1. Запусти базу: `docker compose --env-file .env.study up -d --wait` (на іншому комп'ютері — просто `docker compose up -d --wait`).
2. DBeaver → *Database* → *New Database Connection* → **PostgreSQL**.
3. Заповни: Host `127.0.0.1`, Port `5433`, Database `linkup_study`, Username `linkup_owner`, Password — значення `POSTGRES_PASSWORD` з `.env.study` (або `.env`). *Test Connection* → *Finish*.
4. *Window* → *Preferences* → *Editors* → *SQL Editor* → увімкни **Open separate connection for each editor** (потрібно для розділу 8).
5. *File* → *Open File* → `db/demo.sql`. Угорі редактора обери створене з'єднання.

Як виконувати:

| Що | Клавіші |
| --- | --- |
| Один запит, у якому стоїть курсор | `Ctrl+Enter` |
| Виділений блок `BEGIN … ROLLBACK` як скрипт | виділити → `Alt+X` |
| Діалог «Stop / Retry / Ignore» на очікуваній помилці | **Ignore** |

## 1. Таблиці

1. Ліворуч: *linkup_study* → *Schemas* → *public* → *Tables* — 12 таблиць; *Views* — 4 представлення.
2. Подвійний клік на `users` → вкладки *Columns* (типи, `NOT NULL`), *Constraints* (PK, UNIQUE, CHECK), *Foreign Keys*, *Indexes*, *Data*.
3. У `demo.sql` виконай **1.1** — точна кількість рядків у кожній таблиці.

## 2. ER-діаграма

Правою кнопкою на *public* → *View Diagram*. Покажи:

- `user_interests` між `users` і `interests` — це M:N через проміжну таблицю;
- `join_requests` між `users` і `activities` — теж M:N, але зі своїми полями (`status`, `message`);
- `friendships` з двома лініями до `users`;
- `notifications` з трьома лініями: отримувач (`user_id`), ініціатор (`actor_id`, може бути порожнім), план (`activity_id`, може бути порожнім).

Ту саму діаграму з поясненнями містить [DATABASE.md](DATABASE.md).

## 3. Зв'язки та обмеження цілісності

1. **1.2** — усі зовнішні ключі з правилом видалення (`ON DELETE CASCADE / RESTRICT / SET NULL`).
2. **1.3** — первинні ключі, `UNIQUE` і `CHECK`.
3. **Розділ 2**: виділи від `BEGIN;` до останнього `ROLLBACK;` → `Alt+X`. Має бути **5 помилок** — по одній на кожне обмеження:

| Крок | Очікувана помилка | Що пояснити |
| --- | --- | --- |
| 2.1 | `duplicate key … "users_email_key"` | `UNIQUE`: email не повторюється |
| 2.2 | `violates foreign key constraint "activities_category_id_fkey"` | `FOREIGN KEY`: категорії 999 немає |
| 2.3 | `violates check constraint "activities_max_participants_check"` | `CHECK`: від 2 до 50 учасників |
| 2.4 | `violates check constraint "friendships_order_check"` | пара друзів записується один раз, менший id першим |
| 2.5 | `update or delete on table "categories" violates foreign key constraint` | `ON DELETE RESTRICT`: категорію використовують плани |

Пояснення: після помилки PostgreSQL не виконує інших команд у транзакції; `ROLLBACK TO SAVEPOINT` скасовує лише невдалу команду. Останній `ROLLBACK` гарантує, що дані не змінились.

## 4. JOIN

- **3.1** — `JOIN` чотирьох таблиць: план + організатор + категорія + район.
- **3.2** — M:N: інтереси кожної людини через `user_interests` (`string_agg`).
- **3.3** — `LEFT JOIN`: плани без заявок теж у списку (`requests = 0`).
- **3.4** — `LEFT JOIN` для необов'язкового району в профілі.

## 5. GROUP BY і HAVING

- **4.1** — категорії, де більше одного плану: `WHERE` фільтрує рядки *до* групування, `HAVING` — групи *після*.
- **4.2** — `count(*) FILTER (WHERE …)`: кілька лічильників в одному запиті.
- **4.3** — середній вік за районами з `HAVING count(*) > 1`.

## 6. Спільні інтереси

1. **5.2** — підрахунок «вручну»: `user_interests` з'єднується сама з собою за `interest_id`, далі формула Жаккара `спільні / (мої + чужі − спільні) × 100`.
2. **5.3** — те саме через представлення `v_user_match`. Результати мають збігтися (у демо-даних: Ірина 60 %, Софія 40 %).
3. Приклад для пояснення: в Олени й Ірини по 4 інтереси, спільних 3 → 3 / (4 + 4 − 3) = 3/5 = 60 %.

## 7. Представлення

- **5.1** — `v_activity_capacity`: вільні місця не зберігаються, а рахуються (3НФ).
- **5.4** — `v_interest_counts`, на ньому побудовано `v_user_match`.
- **5.5** — `v_admin_stats`: уся статистика адмінки одним рядком.
- Ліворуч *Views* → `v_user_match` → вкладка *Source*: текст `CREATE VIEW`.

## 8. Тригер

1. **Розділ 6**: виділи від `BEGIN;` до `ROLLBACK;` → `Alt+X`. DBeaver покаже результати двох SELECT:
   - `new_request`, отримувач — організатор плану, ініціатор — Тарас;
   - `request_accepted`, отримувач — Тарас.
2. Пояснення: backend сповіщення про заявки не створює — їх створила функція `notify_on_request()`, яку запускає тригер `join_requests_notify`. id нової заявки ми не вгадуємо через `max(id)`, а отримуємо з `INSERT … RETURNING`.
3. **6.4** — тригер у системному каталозі `pg_trigger`.
4. Ліворуч *Tables* → `join_requests` → вкладка *Triggers*.

## 9. Транзакція й блокування (`SELECT … FOR UPDATE`)

1. Відкрий другий редактор (`Ctrl+]`) і встав туди блок з розділу 8.
2. **Вікно 1:** по одній команді (`Ctrl+Enter`) — `BEGIN;`, потім `SELECT … FOR UPDATE`.
3. **Вікно 2:** `BEGIN;`, потім той самий `SELECT … FOR UPDATE` — запит «висить», бо чекає на блокування.
4. **Вікно 1:** `ROLLBACK;` — вікно 2 одразу отримує рядок.
5. **Вікно 2:** `ROLLBACK;`.

Пояснення: так сайт приймає останнє вільне місце — друга транзакція чекає й після очікування бачить «місць немає». Автоматична перевірка — тест `test_last_place_is_given_only_once`.

## 10. EXPLAIN та індекс

1. **7.1** — список індексів.
2. **7.2** — `EXPLAIN ANALYZE`: шукай рядок `Index Scan using activities_district_starts_idx`. Якщо там `Seq Scan` — це нормально для таблиці з 9 рядків: прочитати все швидше, ніж іти через індекс.
3. **7.3** — виділи блок → `Alt+X`: з `SET LOCAL enable_seqscan = off` план покаже `Index Scan`. `SET LOCAL` діє лише до `ROLLBACK`.
4. Також можна натиснути `Ctrl+Shift+E` на запиті 7.2 — DBeaver покаже план у вигляді дерева.

## 11. Права доступу

- **9.1** — права ролі `linkup_app`: представлення лише `SELECT`, у `users` немає `DELETE`.
- **9.2** — блок → `Alt+X` → помилка `permission denied for table districts`: навіть зламаний сайт не видалить район.

## Що врахувати

- Лічильники id після `ROLLBACK` не повертаються назад: після розділу 6 наступна справжня заявка отримає id на 1 більший. Це нормально (пояснення — на початку `demo.sql`).
- Якщо DBeaver працює в режимі *Manual commit*, команда `BEGIN` може дати попередження «there is already a transaction in progress» — його можна ігнорувати, `ROLLBACK` усе одно все скасує.

## Позначки ручної перевірки

| Розділ | Перевірено в DBeaver (дата, підпис) |
| --- | --- |
| 0. Підключення | |
| 1–2. Таблиці й ER-діаграма | |
| 3. Обмеження (5 помилок) | |
| 4–5. JOIN, GROUP BY / HAVING | |
| 6–7. Спільні інтереси, представлення | |
| 8. Тригер | |
| 9. Блокування у двох вікнах | |
| 10. EXPLAIN | |
| 11. Права | |
