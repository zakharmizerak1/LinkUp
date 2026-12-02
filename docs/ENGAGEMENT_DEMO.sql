-- PostgreSQL. Run only on a disposable database migrated to 0009_engagement.
-- 1. LEFT JOIN keeps users without reviews. AVG excludes hidden reviews.
SELECT u.id, u.name, COALESCE(r.review_count, 0) AS reviews, r.average_rating
FROM users AS u LEFT JOIN v_user_ratings AS r ON r.subject_id = u.id
ORDER BY reviews DESC, u.id;

-- 2. CTE and HAVING over the real report queue.
WITH active_queue AS (
    SELECT author_id, status FROM reports WHERE status IN ('open', 'in_review')
)
SELECT status, COUNT(*) AS reports, COUNT(DISTINCT author_id) AS reporters
FROM active_queue GROUP BY status HAVING COUNT(*) >= 1 ORDER BY status;

-- 3. Compare the plans on disposable data. The planner may prefer a sequential scan.
EXPLAIN (ANALYZE, BUFFERS)
SELECT event_id FROM notifications
WHERE recipient_id = 1 AND read_at IS NULL ORDER BY event_id DESC LIMIT 20;

SELECT id, name, activities, completed FROM v_admin_category_totals
ORDER BY activities DESC, id;

-- 4. Model a temporary queue claim and its pending audit entry.
BEGIN;
INSERT INTO users (name, email, password_hash, city, bio, role, created_at)
VALUES ('SQL demo moderator', 'engagement-mod@example.test', 'fixture', '', '', 'admin', CURRENT_TIMESTAMP),
       ('SQL demo reporter', 'engagement-reporter@example.test', 'fixture', '', '', 'user', CURRENT_TIMESTAMP);
INSERT INTO reports (author_id, target_user_id, reason, created_at)
SELECT author.id, target.id, 'Synthetic report', CURRENT_TIMESTAMP
FROM users AS author CROSS JOIN users AS target
WHERE author.email = 'engagement-reporter@example.test'
  AND target.email = 'engagement-mod@example.test';
WITH next_report AS (
    SELECT id FROM reports WHERE status = 'open' AND reason = 'Synthetic report' ORDER BY id LIMIT 1 FOR UPDATE
), moderator AS (
    SELECT id FROM users WHERE email = 'engagement-mod@example.test' AND role = 'admin'
), claimed AS (
    UPDATE reports SET status = 'in_review'
    WHERE id IN (SELECT id FROM next_report) AND EXISTS (SELECT 1 FROM moderator)
    RETURNING id
)
INSERT INTO moderation_decisions (actor_id, report_id, action, reason, created_at)
SELECT moderator.id, claimed.id, 'begin_report_review', 'SQL demonstration', CURRENT_TIMESTAMP
FROM moderator CROSS JOIN claimed RETURNING report_id, action;
ROLLBACK;

-- The temporary audit row is absent after rollback.
SELECT COUNT(*) FROM moderation_decisions WHERE reason = 'SQL demonstration';
