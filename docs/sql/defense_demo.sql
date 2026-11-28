-- Run with psql on a disposable migrated PostgreSQL database.
\set ON_ERROR_STOP on
BEGIN;
INSERT INTO categories (name) VALUES ('SQL demonstration ' || txid_current()) RETURNING id AS category_id \gset
INSERT INTO users (name,email,password_hash,city,bio,created_at)
VALUES ('Demo organizer','sql-demo-' || txid_current() || '@example.test','unused','Львів','',now())
RETURNING id AS host_id \gset
INSERT INTO activities (host_id,category_id,title,description,city,location,starts_at,max_participants,created_at)
VALUES (:host_id,:category_id,'SQL workshop','','Львів','',now()+interval '1 day',4,now())
RETURNING id AS activity_id \gset

-- JOIN pairs each activity with its real category.
SELECT a.title, c.name FROM activities a JOIN categories c ON c.id = a.category_id WHERE a.id = :activity_id;
-- LEFT JOIN retains an activity without participant requests.
SELECT a.id, count(j.id) AS requests
FROM activities a LEFT JOIN join_requests j ON j.activity_id = a.id
WHERE a.id = :activity_id GROUP BY a.id HAVING count(j.id) = 0;
-- CTE and correlated subquery keep available activities without unresolved requests.
WITH available AS (SELECT activity_id, spots_left FROM v_activity_capacity WHERE spots_left > 0)
SELECT * FROM available a WHERE a.activity_id = :activity_id AND NOT EXISTS (
    SELECT FROM join_requests j WHERE j.activity_id = a.activity_id AND j.status = 'pending' AND j.ended_at IS NULL
);
SELECT * FROM v_activity_statistics WHERE category_id = :category_id;
SELECT jaccard_percent(2, 5) AS match_percent, distance_km(49.84, 24.03, 49.83, 24.04) AS km;
-- A small fixture can legitimately use a sequential scan. Read the actual plan.
EXPLAIN (ANALYZE, BUFFERS) SELECT id FROM activities
WHERE status = 'open' AND category_id = :category_id AND starts_at > now() ORDER BY starts_at, id;
-- This lock is the same parent row locked by the acceptance transaction.
SELECT id FROM activities WHERE id = :activity_id FOR UPDATE;
ROLLBACK;
