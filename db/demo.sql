-- LinkUp — SQL-приклади для демонстрації в DBeaver (база linkup_study, користувач linkup_owner).
--
-- ЯК ВИКОНУВАТИ
--   * Запит, що лише читає (SELECT, EXPLAIN): постав курсор у запит і натисни Ctrl+Enter.
--   * Блок «BEGIN … ROLLBACK» (розділи 2, 6, 7.3, 8): виділи весь блок від BEGIN до ROLLBACK
--     включно й натисни Alt+X («Execute script»). DBeaver виконає команди по черзі й покаже
--     результат кожного SELECT в окремій вкладці.
--   * Якщо DBeaver на помилці питає «Stop / Retry / Ignore» — обери Ignore: помилка в розділі 2
--     очікувана, а наступна команда ROLLBACK TO SAVEPOINT повертає транзакцію до робочого стану.
--
-- ЧОМУ ДАНІ НЕ ЗМІНЮЮТЬСЯ
--   Усі команди запису стоять між BEGIN і ROLLBACK, тому після блоку база така сама, як до нього.
--   Після помилки PostgreSQL вважає всю транзакцію зіпсованою («current transaction is aborted»)
--   і не виконує жодної команди, доки не буде ROLLBACK. SAVEPOINT — це «точка збереження»
--   всередині транзакції: ROLLBACK TO SAVEPOINT скасовує лише невдалу команду, і можна йти далі.
--
-- ЩО ROLLBACK НЕ ВІДКОЧУЄ
--   Лічильники id (sequence / IDENTITY). Якщо в блоці INSERT отримав id = 15, після ROLLBACK рядка
--   немає, але наступна справжня вставка отримає 16, а не 15. Це нормальна поведінка PostgreSQL:
--   лічильник не чекає завершення транзакцій, щоб паралельні вставки не блокували одна одну.
--   Дірки в id не є помилкою — id лише унікальний, а не «порядковий номер без пропусків».

-- ============================================================================
-- 1. Структура: таблиці, ключі, обмеження
-- ============================================================================

-- 1.1. Точна кількість рядків у кожній із 12 таблиць.
SELECT 'districts' AS table_name, count(*) AS row_count FROM districts
UNION ALL SELECT 'categories',     count(*) FROM categories
UNION ALL SELECT 'interests',      count(*) FROM interests
UNION ALL SELECT 'users',          count(*) FROM users
UNION ALL SELECT 'user_interests', count(*) FROM user_interests
UNION ALL SELECT 'activities',     count(*) FROM activities
UNION ALL SELECT 'join_requests',  count(*) FROM join_requests
UNION ALL SELECT 'friendships',    count(*) FROM friendships
UNION ALL SELECT 'messages',       count(*) FROM messages
UNION ALL SELECT 'notifications',  count(*) FROM notifications
UNION ALL SELECT 'sessions',       count(*) FROM sessions
UNION ALL SELECT 'login_attempts', count(*) FROM login_attempts;

-- 1.2. Зовнішні ключі: таблиця, назва обмеження й повне визначення
--      (які стовпці, на яку таблицю посилаються, що буде при видаленні).
--      pg_constraint — системний каталог PostgreSQL з усіма обмеженнями; contype = 'f' — FOREIGN KEY.
SELECT conrelid::regclass         AS table_name,
       conname                    AS constraint_name,
       pg_get_constraintdef(oid)  AS definition
FROM pg_constraint
WHERE contype = 'f' AND connamespace = 'public'::regnamespace
ORDER BY 1, 2;

-- 1.3. Первинні ключі, UNIQUE і CHECK (contype: p — PRIMARY KEY, u — UNIQUE, c — CHECK).
SELECT conrelid::regclass AS table_name, contype, conname, pg_get_constraintdef(oid) AS definition
FROM pg_constraint
WHERE contype IN ('p', 'u', 'c') AND connamespace = 'public'::regnamespace
ORDER BY 1, 2, 3;

-- ============================================================================
-- 2. Обмеження цілісності в дії
-- ============================================================================
-- Виділи весь блок від BEGIN до ROLLBACK і натисни Alt+X. Кожна з п'яти команд між
-- SAVEPOINT і ROLLBACK TO SAVEPOINT має завершитися помилкою — це і є демонстрація:
-- навіть в обхід сайту база не прийме некоректних даних.

BEGIN;

SAVEPOINT unique_demo;
-- 2.1. UNIQUE: email уже зайнятий → ERROR: duplicate key value violates unique constraint "users_email_key"
INSERT INTO users (email, password_hash, name, birth_date)
VALUES ('olena@demo.linkup', 'x', 'Копія', '2000-01-01');
ROLLBACK TO SAVEPOINT unique_demo;

SAVEPOINT fk_demo;
-- 2.2. FOREIGN KEY: категорії 999 не існує → ERROR: ... violates foreign key constraint "activities_category_id_fkey"
INSERT INTO activities (host_id, category_id, district_id, title, location, starts_at, max_participants)
VALUES (1, 999, 1, 'Тест', 'Десь', now() + interval '1 day', 4);
ROLLBACK TO SAVEPOINT fk_demo;

SAVEPOINT check_demo;
-- 2.3. CHECK: учасників має бути від 2 до 50 → ERROR: ... violates check constraint "activities_max_participants_check"
UPDATE activities SET max_participants = 1 WHERE id = 1;
ROLLBACK TO SAVEPOINT check_demo;

SAVEPOINT pair_demo;
-- 2.4. CHECK: пара друзів зберігається впорядкованою (менший id першим) → "friendships_order_check"
INSERT INTO friendships (user_low_id, user_high_id, requested_by) VALUES (5, 2, 5);
ROLLBACK TO SAVEPOINT pair_demo;

SAVEPOINT restrict_demo;
-- 2.5. ON DELETE RESTRICT: категорію, яку використовують плани, видалити не можна → "activities_category_id_fkey"
DELETE FROM categories WHERE id = (SELECT category_id FROM activities ORDER BY id LIMIT 1);
ROLLBACK TO SAVEPOINT restrict_demo;

ROLLBACK;

-- ============================================================================
-- 3. JOIN: зв'язки 1:N і M:N
-- ============================================================================

-- 3.1. 1:N — найближчі плани з організатором, категорією й районом (JOIN чотирьох таблиць).
SELECT a.id, a.title, to_char(a.starts_at AT TIME ZONE 'Europe/Kyiv', 'DD.MM HH24:MI') AS starts,
       u.name AS host, c.name AS category, d.name AS district
FROM activities a
JOIN users u      ON u.id = a.host_id
JOIN categories c ON c.id = a.category_id
JOIN districts d  ON d.id = a.district_id
WHERE a.status = 'open' AND a.starts_at > now()
ORDER BY a.starts_at;

-- 3.2. M:N — інтереси кожної людини через проміжну таблицю user_interests.
SELECT u.name, string_agg(i.name, ', ' ORDER BY i.name) AS interests
FROM users u
JOIN user_interests ui ON ui.user_id = u.id
JOIN interests i       ON i.id = ui.interest_id
GROUP BY u.id, u.name
ORDER BY u.name;

-- 3.3. LEFT JOIN — усі плани, навіть ті, на які ще ніхто не подав заявку (requests = 0).
SELECT a.title, count(r.id) AS requests
FROM activities a
LEFT JOIN join_requests r ON r.activity_id = a.id
GROUP BY a.id, a.title
ORDER BY requests, a.title;

-- 3.4. Необов'язковий зв'язок: район у профілі може бути порожнім (NULL), тому LEFT JOIN.
SELECT u.name, coalesce(d.name, '— не вказано —') AS district
FROM users u
LEFT JOIN districts d ON d.id = u.district_id
ORDER BY u.name;

-- ============================================================================
-- 4. GROUP BY / HAVING і агрегатні функції
-- ============================================================================

-- 4.1. Популярні категорії: лише ті, де більше одного плану.
SELECT c.name, count(*) AS activities
FROM activities a
JOIN categories c ON c.id = a.category_id
GROUP BY c.name
HAVING count(*) > 1
ORDER BY activities DESC;

-- 4.2. Заявки за статусами в кожному районі (FILTER — умовний підрахунок).
SELECT d.name AS district,
       count(*) FILTER (WHERE r.status = 'pending')  AS pending,
       count(*) FILTER (WHERE r.status = 'accepted') AS accepted,
       count(*) FILTER (WHERE r.status = 'rejected') AS rejected
FROM join_requests r
JOIN activities a ON a.id = r.activity_id
JOIN districts d  ON d.id = a.district_id
GROUP BY d.name
ORDER BY d.name;

-- 4.3. Середній вік людей за районами, де живе більше однієї людини.
SELECT d.name AS district, count(*) AS people,
       round(avg(extract(year FROM age(u.birth_date))), 1) AS avg_age
FROM users u
JOIN districts d ON d.id = u.district_id
GROUP BY d.name
HAVING count(*) > 1
ORDER BY avg_age;

-- ============================================================================
-- 5. Спільні інтереси й представлення (VIEW)
-- ============================================================================

-- 5.1. Вільні місця в кожному плані (організатор займає одне місце).
SELECT a.title, v.max_participants, v.accepted_count, v.free_places
FROM v_activity_capacity v
JOIN activities a ON a.id = v.activity_id
ORDER BY v.free_places;

-- 5.2. Спільні інтереси «вручну»: Олена і кожна людина, з якою в неї є хоча б один спільний інтерес.
--      Формула Жаккара: спільні / (мої + чужі − спільні) × 100.
WITH me AS (SELECT id FROM users WHERE email = 'olena@demo.linkup'),
     counts AS (SELECT user_id, count(*) AS total FROM user_interests GROUP BY user_id)
SELECT other.name,
       count(*)  AS shared,
       mc.total  AS mine,
       oc.total  AS theirs,
       round(100.0 * count(*) / (mc.total + oc.total - count(*))) AS match_percent
FROM user_interests mine
JOIN user_interests theirs ON theirs.interest_id = mine.interest_id
JOIN users other  ON other.id = theirs.user_id
JOIN counts mc    ON mc.user_id = mine.user_id
JOIN counts oc    ON oc.user_id = other.id
WHERE mine.user_id = (SELECT id FROM me) AND other.id <> mine.user_id
GROUP BY other.id, other.name, mc.total, oc.total
ORDER BY match_percent DESC, other.name;

-- 5.3. Те саме через представлення v_user_match — результат має збігтися з 5.2.
SELECT u.name, m.shared_count, m.match_percent
FROM v_user_match m
JOIN users u ON u.id = m.other_id
WHERE m.viewer_id = (SELECT id FROM users WHERE email = 'olena@demo.linkup')
ORDER BY m.match_percent DESC, u.name;

-- 5.4. Кількість інтересів кожної людини (представлення, на якому побудовано v_user_match).
SELECT u.name, v.total FROM v_interest_counts v JOIN users u ON u.id = v.user_id ORDER BY u.name;

-- 5.5. Статистика адмінпанелі одним рядком.
SELECT * FROM v_admin_stats;

-- ============================================================================
-- 6. Тригер join_requests_notify (функція notify_on_request)
-- ============================================================================
-- Виділи весь блок від BEGIN до ROLLBACK і натисни Alt+X.
-- id нової заявки не шукаємо через max(id): його повертає сам INSERT (RETURNING) і ми
-- зберігаємо його в тимчасовій таблиці, яка зникне разом з транзакцією.

BEGIN;
CREATE TEMP TABLE demo_request (request_id integer, activity_id integer) ON COMMIT DROP;

-- 6.1. Тарас подає заявку на найближчий чужий план, де його заявки ще немає.
WITH new_request AS (
    INSERT INTO join_requests (activity_id, user_id, message)
    SELECT a.id, t.id, 'Можна з вами?'
    FROM activities a, users t
    WHERE t.email = 'taras@demo.linkup' AND a.host_id <> t.id AND a.status = 'open' AND a.starts_at > now()
      AND NOT EXISTS (SELECT 1 FROM join_requests r WHERE r.activity_id = a.id AND r.user_id = t.id)
    ORDER BY a.starts_at
    LIMIT 1
    RETURNING id, activity_id
)
INSERT INTO demo_request SELECT id, activity_id FROM new_request;

-- 6.2. Тригер сам створив сповіщення організатору (kind = new_request).
SELECT n.kind, host.name AS recipient, actor.name AS actor, a.title
FROM notifications n
JOIN demo_request d ON d.activity_id = n.activity_id
JOIN users host     ON host.id = n.user_id
JOIN users actor    ON actor.id = n.actor_id
JOIN activities a   ON a.id = n.activity_id
WHERE n.kind = 'new_request' AND actor.email = 'taras@demo.linkup';

-- 6.3. Організатор приймає саме цю заявку — тригер сповіщає Тараса (kind = request_accepted).
UPDATE join_requests SET status = 'accepted', decided_at = now()
WHERE id = (SELECT request_id FROM demo_request);

SELECT n.kind, u.name AS recipient, a.title
FROM notifications n
JOIN demo_request d ON d.activity_id = n.activity_id
JOIN users u        ON u.id = n.user_id
JOIN activities a   ON a.id = n.activity_id
WHERE n.kind = 'request_accepted' AND u.email = 'taras@demo.linkup';

ROLLBACK;   -- заявки й обох сповіщень більше немає (але лічильник id заявок зсунувся — див. початок файлу)

-- 6.4. Сам тригер і його функція в системному каталозі.
SELECT tgname AS trigger_name, tgrelid::regclass AS on_table, tgfoid::regproc AS function_name
FROM pg_trigger
WHERE NOT tgisinternal;

-- ============================================================================
-- 7. Індекси та EXPLAIN
-- ============================================================================

-- 7.1. Усі індекси схеми.
SELECT tablename, indexname, indexdef FROM pg_indexes WHERE schemaname = 'public' ORDER BY 1, 2;

-- 7.2. План запиту пошуку за районом і датою. Шукай у результаті рядок «Index Scan using
--      activities_district_starts_idx». На таблиці з кількох рядків планувальник може обрати й Seq Scan
--      (прочитати все цілком дешевше) — це залежить від статистики таблиці. Тоді виконай 7.3.
EXPLAIN ANALYZE
SELECT id, title FROM activities
WHERE district_id = 1 AND starts_at > now()
ORDER BY starts_at;

-- 7.3. Щоб показати, що індекс activities_district_starts_idx справді придатний для цього запиту,
--      вимикаємо послідовне сканування лише в межах транзакції (SET LOCAL). Виділи блок і Alt+X.
--      Очікуваний рядок плану: Index Scan using activities_district_starts_idx on activities.
BEGIN;
SET LOCAL enable_seqscan = off;
EXPLAIN ANALYZE
SELECT id, title FROM activities
WHERE district_id = 1 AND starts_at > now()
ORDER BY starts_at;
ROLLBACK;

-- ============================================================================
-- 8. Транзакція з блокуванням рядка (SELECT … FOR UPDATE)
-- ============================================================================
-- Так backend приймає заявку (backend/routers/requests.py, функції lock_activity і decide).
--
-- Демонстрація конкуренції у двох вікнах:
--   1) Відкрий другий SQL-редактор (Ctrl+]). Перевір, що в налаштуваннях DBeaver увімкнено
--      «Open separate connection for each editor» — інакше обидва вікна працюють в одному з'єднанні.
--   2) У першому вікні виконай BEGIN і перший SELECT … FOR UPDATE (по одній команді, Ctrl+Enter).
--   3) У другому вікні виконай ті самі BEGIN і SELECT … FOR UPDATE — запит «зависне»: він чекає.
--   4) У першому вікні виконай ROLLBACK — друге вікно одразу отримає рядок.
--   5) У другому вікні теж виконай ROLLBACK.

BEGIN;
SELECT id, title, max_participants FROM activities WHERE id = 1 FOR UPDATE;   -- 1) блокуємо план
SELECT free_places FROM v_activity_capacity WHERE activity_id = 1;            -- 2) рахуємо місця
-- 3) у застосунку: якщо free_places > 0 — змінюємо статус заявки й COMMIT; інакше «Вільних місць немає».
ROLLBACK;

-- ============================================================================
-- 9. Розмежування доступу (db/grants.sql)
-- ============================================================================

-- 9.1. Права ролі застосунку. Представлення — лише SELECT; райони — лише SELECT;
--      users і join_requests — без DELETE (людей блокують, заявки скасовують статусом).
SELECT table_name, string_agg(privilege_type, ', ' ORDER BY privilege_type) AS privileges
FROM information_schema.role_table_grants
WHERE grantee = 'linkup_app'
GROUP BY table_name
ORDER BY table_name;

-- 9.2. Перевірка від імені ролі застосунку: команда має завершитися помилкою
--      «permission denied for table districts». Виділи блок і Alt+X (обери Ignore на помилці).
BEGIN;
SET LOCAL ROLE linkup_app;
DELETE FROM districts WHERE id = 1;
ROLLBACK;
