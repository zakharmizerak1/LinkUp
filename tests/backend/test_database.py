"""Перевірки самої бази даних: таблиці, обмеження цілісності, тригер, представлення, блокування."""

import psycopg
import pytest

from .conftest import TEST_DB_URL, sql

EXPECTED_TABLES = {
    "districts", "categories", "interests", "users", "user_interests", "activities",
    "join_requests", "friendships", "messages", "notifications", "sessions", "login_attempts",
}


def test_twelve_tables_and_views_exist():
    tables = {name for (name,) in sql(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' AND table_type = 'BASE TABLE'")}
    views = {name for (name,) in sql("SELECT table_name FROM information_schema.views WHERE table_schema = 'public'")}
    assert tables == EXPECTED_TABLES
    assert views == {"v_activity_capacity", "v_interest_counts", "v_user_match", "v_admin_stats"}


def run_and_expect(error, query: str, *params):
    with pytest.raises(error):
        with psycopg.connect(TEST_DB_URL, autocommit=True) as conn:
            conn.execute(query, params)


def test_unique_email():
    run_and_expect(psycopg.errors.UniqueViolation,
                   "INSERT INTO users (email, password_hash, name, birth_date) "
                   "VALUES ('olena@demo.linkup', 'x', 'Копія', '2000-01-01')")


def test_email_must_be_lowercase():
    run_and_expect(psycopg.errors.CheckViolation,
                   "INSERT INTO users (email, password_hash, name, birth_date) "
                   "VALUES ('Big@Test.linkup', 'x', 'Тест', '2000-01-01')")


def test_friendship_pair_order_is_checked():
    run_and_expect(psycopg.errors.CheckViolation,
                   "INSERT INTO friendships (user_low_id, user_high_id, requested_by) VALUES (5, 2, 5)")


def test_friendship_requester_must_be_in_pair():
    run_and_expect(psycopg.errors.CheckViolation,
                   "INSERT INTO friendships (user_low_id, user_high_id, requested_by) VALUES (2, 6, 4)")


def test_capacity_range_check():
    run_and_expect(psycopg.errors.CheckViolation,
                   "UPDATE activities SET max_participants = 1 WHERE id = 1")


def test_point_needs_both_coordinates():
    run_and_expect(psycopg.errors.CheckViolation,
                   "UPDATE activities SET longitude = NULL WHERE id = 1")


def test_pending_request_has_no_decision_date():
    run_and_expect(psycopg.errors.CheckViolation,
                   "UPDATE join_requests SET decided_at = now() WHERE id = 2")


def test_one_request_per_user_and_activity():
    run_and_expect(psycopg.errors.UniqueViolation,
                   "INSERT INTO join_requests (activity_id, user_id) VALUES (1, 5)")


def test_category_in_use_cannot_be_deleted():
    run_and_expect(psycopg.errors.ForeignKeyViolation, "DELETE FROM categories WHERE id = 4")


def test_message_to_self_is_rejected():
    run_and_expect(psycopg.errors.CheckViolation,
                   "INSERT INTO messages (sender_id, recipient_id, body) VALUES (1, 1, 'я')")


def test_trigger_notifies_host_about_new_request_and_applicant_about_decision():
    activity_id = sql("INSERT INTO activities (host_id, category_id, district_id, title, location, starts_at, "
                      "max_participants) VALUES (8, 5, 3, 'Тригер-тест', 'Кав''ярня', now() + interval '3 days', 4) "
                      "RETURNING id")[0][0]
    request_id = sql("INSERT INTO join_requests (activity_id, user_id) VALUES (%s, 6) RETURNING id", activity_id)[0][0]
    assert sql("SELECT user_id, kind, actor_id FROM notifications WHERE activity_id = %s", activity_id) == [
        (8, "new_request", 6)]

    sql("UPDATE join_requests SET status = 'accepted', decided_at = now() WHERE id = %s", request_id)
    kinds = sql("SELECT user_id, kind FROM notifications WHERE activity_id = %s ORDER BY id", activity_id)
    assert kinds == [(8, "new_request"), (6, "request_accepted")]


def test_capacity_view_counts_accepted_requests():
    # Активність 7: максимум 3, організатор + 2 прийняті → 0 вільних місць.
    assert sql("SELECT accepted_count, free_places FROM v_activity_capacity WHERE activity_id = 7") == [(2, 0)]


def test_match_view_uses_jaccard_percent():
    # Олена {кіно, фото, кава, книги} і Софія {кіно, книги, музика}: спільних 2, різних 5 → 40 %.
    assert sql("SELECT shared_count, match_percent FROM v_user_match WHERE viewer_id = 1 AND other_id = 5") == [(2, 40)]
    # Збіг симетричний.
    assert sql("SELECT match_percent FROM v_user_match WHERE viewer_id = 5 AND other_id = 1") == [(40,)]


def test_deleting_user_cascades_to_links():
    user_id = sql("INSERT INTO users (email, password_hash, name, birth_date) "
                  "VALUES ('cascade@test.linkup', 'x', 'Каскад', '2000-01-01') RETURNING id")[0][0]
    sql("INSERT INTO user_interests VALUES (%s, 1), (%s, 2)", user_id, user_id)
    sql("DELETE FROM users WHERE id = %s", user_id)
    assert sql("SELECT count(*) FROM user_interests WHERE user_id = %s", user_id) == [(0,)]


def test_row_lock_blocks_second_transaction():
    """SELECT ... FOR UPDATE: поки перша транзакція тримає рядок, друга не може його заблокувати."""
    with psycopg.connect(TEST_DB_URL) as first, psycopg.connect(TEST_DB_URL) as second:
        first.execute("SELECT id FROM activities WHERE id = 1 FOR UPDATE")
        with pytest.raises(psycopg.errors.LockNotAvailable):
            second.execute("SELECT id FROM activities WHERE id = 1 FOR UPDATE NOWAIT")
        first.rollback()
        second.rollback()
        # Після завершення першої транзакції рядок вільний.
        second.execute("SELECT id FROM activities WHERE id = 1 FOR UPDATE NOWAIT")


@pytest.mark.parametrize("query", [
    "CREATE TABLE hack (id int)",                       # схему змінює лише власник
    "DELETE FROM districts WHERE id = 6",               # райони лише для читання
    "DELETE FROM users WHERE id = 8",                   # користувачів не видаляють, а блокують
    "DELETE FROM join_requests WHERE id = 1",           # заявку скасовують статусом
    "UPDATE sessions SET expires_at = now()",           # сесії не змінюються
])
def test_app_role_has_only_needed_privileges(query):
    """db/grants.sql: роль linkup_app не може того, що застосунку не потрібно."""
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with psycopg.connect(TEST_DB_URL, autocommit=True) as conn:
            conn.execute("SET ROLE linkup_app")
            conn.execute(query)


def test_app_role_reads_views_but_cannot_write_them():
    grants = sql("SELECT table_name, string_agg(privilege_type, ',' ORDER BY privilege_type) "
                 "FROM information_schema.role_table_grants "
                 "WHERE grantee = 'linkup_app' AND table_name LIKE 'v%%' GROUP BY table_name")
    assert sorted(grants) == [("v_activity_capacity", "SELECT"), ("v_admin_stats", "SELECT"),
                              ("v_interest_counts", "SELECT"), ("v_user_match", "SELECT")]
