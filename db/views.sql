-- LinkUp — представлення (VIEW). Виконується після schema.sql.

-- Скільки місць зайнято в кожній активності.
-- Організатор теж учасник, тому вільні місця = максимум − 1 − прийняті заявки.
CREATE VIEW v_activity_capacity AS
SELECT a.id AS activity_id,
       a.max_participants,
       count(r.id) FILTER (WHERE r.status = 'accepted')                         AS accepted_count,
       a.max_participants - 1 - count(r.id) FILTER (WHERE r.status = 'accepted') AS free_places
FROM activities a
LEFT JOIN join_requests r ON r.activity_id = a.id
GROUP BY a.id, a.max_participants;

-- Кількість інтересів кожного користувача.
CREATE VIEW v_interest_counts AS
SELECT user_id, count(*) AS total
FROM user_interests
GROUP BY user_id;

-- Збіг інтересів для кожної пари людей, у яких є хоча б один спільний інтерес.
-- match_percent — коефіцієнт Жаккара: спільні / (усі різні інтереси обох) × 100.
-- Приклад: у мене {біг, кіно, музика}, у тебе {кіно, музика, фото, ігри}:
--   спільних 2, різних разом 5 → 40 %.
CREATE VIEW v_user_match AS
SELECT mine.user_id   AS viewer_id,
       theirs.user_id AS other_id,
       count(*)       AS shared_count,
       round(100.0 * count(*) / (mc.total + tc.total - count(*)))::integer AS match_percent
FROM user_interests mine
JOIN user_interests theirs ON theirs.interest_id = mine.interest_id
                          AND theirs.user_id <> mine.user_id
JOIN v_interest_counts mc ON mc.user_id = mine.user_id
JOIN v_interest_counts tc ON tc.user_id = theirs.user_id
GROUP BY mine.user_id, theirs.user_id, mc.total, tc.total;

-- Загальна статистика для адмінпанелі одним запитом.
CREATE VIEW v_admin_stats AS
SELECT (SELECT count(*) FROM users)                                    AS users_total,
       (SELECT count(*) FROM users WHERE is_blocked)                   AS users_blocked,
       (SELECT count(*) FROM activities)                               AS activities_total,
       (SELECT count(*) FROM activities
         WHERE status = 'open' AND starts_at > now())                  AS activities_upcoming,
       (SELECT count(*) FROM join_requests WHERE status = 'pending')   AS requests_pending,
       (SELECT count(*) FROM join_requests WHERE status = 'accepted')  AS requests_accepted,
       (SELECT count(*) FROM friendships WHERE status = 'accepted')    AS friendships_total,
       (SELECT count(*) FROM messages)                                 AS messages_total;
