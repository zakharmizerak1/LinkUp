-- LinkUp — SQL-приклади для демонстрації в DBeaver (база linkup_study, користувач linkup_owner).
-- Виконуй блоки по одному (Ctrl+Enter — поточний запит). Блоки, що змінюють дані,
-- загорнуті в BEGIN … ROLLBACK, тому база після демонстрації не змінюється.

-- ============================================================================
-- 1. Структура: таблиці, ключі, зв'язки
-- ============================================================================

-- 1.1. Усі таблиці й кількість рядків у кожній.
SELECT relname AS table_name, n_live_tup AS approx_rows
FROM pg_stat_user_tables
ORDER BY relname;

-- 1.2. Зовнішні ключі: яка таблиця на яку посилається і що буде при видаленні.
SELECT tc.table_name, kcu.column_name, ccu.table_name AS references_table,
       rc.delete_rule
FROM information_schema.table_constraints tc
JOIN information_schema.key_column_usage kcu ON kcu.constraint_name = tc.constraint_name
JOIN information_schema.constraint_column_usage ccu ON ccu.constraint_name = tc.constraint_name
JOIN information_schema.referential_constraints rc ON rc.constraint_name = tc.constraint_name
WHERE tc.constraint_type = 'FOREIGN KEY'
ORDER BY tc.table_name, kcu.column_name;

-- 1.3. Усі CHECK-обмеження схеми.
SELECT conrelid::regclass AS table_name, conname, pg_get_constraintdef(oid) AS definition
FROM pg_constraint
WHERE contype = 'c' AND connamespace = 'public'::regnamespace
ORDER BY 1, 2;

-- ============================================================================
-- 2. Обмеження цілісності в дії (кожен запит має завершитися помилкою)
-- ============================================================================

-- 2.1. UNIQUE: email уже зайнятий.
INSERT INTO users (email, password_hash, name, birth_date)
VALUES ('olena@demo.linkup', 'x', 'Копія', '2000-01-01');

-- 2.2. FOREIGN KEY: категорії 999 не існує.
INSERT INTO activities (host_id, category_id, district_id, title, location, starts_at, max_participants)
VALUES (1, 999, 1, 'Тест', 'Десь', now() + interval '1 day', 4);

-- 2.3. CHECK: кількість учасників має бути від 2 до 50.
UPDATE activities SET max_participants = 1 WHERE id = 1;

-- 2.4. CHECK: дружба зберігається впорядкованою парою (менший id першим).
INSERT INTO friendships (user_low_id, user_high_id, requested_by) VALUES (5, 2, 5);

-- 2.5. ON DELETE RESTRICT: категорію, яку використовують активності, видалити не можна.
DELETE FROM categories WHERE id = (SELECT category_id FROM activities LIMIT 1);

-- ============================================================================
-- 3. JOIN: зв'язки 1:N і M:N
-- ============================================================================

-- 3.1. 1:N — найближчі плани з організатором, категорією й районом.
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

-- 3.3. LEFT JOIN — плани разом з тими, на які ще ніхто не подав заявку.
SELECT a.title, count(r.id) AS requests
FROM activities a
LEFT JOIN join_requests r ON r.activity_id = a.id
GROUP BY a.id, a.title
ORDER BY requests, a.title;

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
-- 5. Представлення (VIEW)
-- ============================================================================

-- 5.1. Вільні місця в кожному плані.
SELECT a.title, v.max_participants, v.accepted_count, v.free_places
FROM v_activity_capacity v
JOIN activities a ON a.id = v.activity_id
ORDER BY v.free_places;

-- 5.2. Відсоток збігу інтересів (коефіцієнт Жаккара) для Олени.
SELECT u.name, m.shared_count, m.match_percent
FROM v_user_match m
JOIN users u ON u.id = m.other_id
WHERE m.viewer_id = (SELECT id FROM users WHERE email = 'olena@demo.linkup')
ORDER BY m.match_percent DESC;

-- 5.3. Те саме «вручну», щоб пояснити формулу: спільні / (мої + чужі − спільні) × 100.
WITH me AS (SELECT id FROM users WHERE email = 'olena@demo.linkup'),
     counts AS (SELECT user_id, count(*) AS total FROM user_interests GROUP BY user_id)
SELECT other.name,
       count(*)                AS shared,
       mc.total                AS mine,
       oc.total                AS theirs,
       round(100.0 * count(*) / (mc.total + oc.total - count(*))) AS match_percent
FROM user_interests mine
JOIN user_interests theirs ON theirs.interest_id = mine.interest_id
JOIN users other  ON other.id = theirs.user_id
JOIN counts mc    ON mc.user_id = mine.user_id
JOIN counts oc    ON oc.user_id = other.id
WHERE mine.user_id = (SELECT id FROM me) AND other.id <> mine.user_id
GROUP BY other.id, other.name, mc.total, oc.total
ORDER BY match_percent DESC;

-- 5.4. Статистика адмінпанелі одним рядком.
SELECT * FROM v_admin_stats;

-- ============================================================================
-- 6. Тригер notify_on_request
-- ============================================================================
-- Виконуй увесь блок разом (виділи від BEGIN до ROLLBACK і натисни Alt+X).

BEGIN;
-- Тарас подає заявку на найближчий чужий план, де його ще немає.
INSERT INTO join_requests (activity_id, user_id, message)
SELECT a.id, t.id, 'Можна з вами?'
FROM activities a, users t
WHERE t.email = 'taras@demo.linkup' AND a.host_id <> t.id AND a.status = 'open' AND a.starts_at > now()
  AND NOT EXISTS (SELECT 1 FROM join_requests r WHERE r.activity_id = a.id AND r.user_id = t.id)
ORDER BY a.starts_at
LIMIT 1;
-- Тригер сам створив сповіщення організатору:
SELECT n.kind, host.name AS recipient, actor.name AS actor, a.title
FROM notifications n
JOIN users host   ON host.id = n.user_id
JOIN users actor  ON actor.id = n.actor_id
JOIN activities a ON a.id = n.activity_id
ORDER BY n.id DESC LIMIT 1;
-- Організатор приймає заявку — тригер сповіщає Тараса:
UPDATE join_requests SET status = 'accepted', decided_at = now()
WHERE id = (SELECT max(id) FROM join_requests);
SELECT n.kind, u.name AS recipient FROM notifications n JOIN users u ON u.id = n.user_id
ORDER BY n.id DESC LIMIT 1;
ROLLBACK;

-- ============================================================================
-- 7. Індекси та EXPLAIN
-- ============================================================================

-- 7.1. Усі індекси схеми.
SELECT tablename, indexname, indexdef FROM pg_indexes WHERE schemaname = 'public' ORDER BY 1, 2;

-- 7.2. План запиту пошуку за районом і датою. На малих даних PostgreSQL може обрати Seq Scan
-- (прочитати всю таблицю дешевше), тому другий запуск вимикає послідовне сканування,
-- щоб показати використання індексу activities_district_starts_idx.
EXPLAIN ANALYZE
SELECT id, title FROM activities
WHERE district_id = 1 AND starts_at > now()
ORDER BY starts_at;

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
-- Так backend приймає заявку (app/routers/requests.py, функції lock_activity і decide).
-- Для демонстрації конкуренції відкрий другий SQL-редактор DBeaver (окреме з'єднання)
-- і виконай там той самий SELECT … FOR UPDATE: він чекатиме, доки тут не буде COMMIT або ROLLBACK.

BEGIN;
SELECT id, title, max_participants FROM activities WHERE id = 1 FOR UPDATE;   -- 1) блокуємо план
SELECT free_places FROM v_activity_capacity WHERE activity_id = 1;            -- 2) рахуємо місця
-- 3) якщо free_places > 0 — змінюємо статус заявки й COMMIT; інакше ROLLBACK і «Вільних місць немає».
ROLLBACK;

-- ============================================================================
-- 9. Розмежування доступу
-- ============================================================================

-- Роль застосунку може читати й змінювати дані, але не схему.
SELECT grantee, table_name, string_agg(privilege_type, ', ' ORDER BY privilege_type) AS privileges
FROM information_schema.role_table_grants
WHERE grantee = 'linkup_app'
GROUP BY grantee, table_name
ORDER BY table_name;
