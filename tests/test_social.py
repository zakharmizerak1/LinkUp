"""Друзі, особисті повідомлення, сповіщення й адмінпанель."""

import time
from concurrent.futures import ThreadPoolExecutor

import psycopg

from .conftest import TEST_DB_URL, make_admin, register, sql


def befriend(a, b):
    assert a.post("/api/friends", json={"user_id": b.user["id"]}).status_code == 201
    assert b.post(f"/api/friends/{a.user['id']}/accept").status_code == 200


def test_friend_request_flow():
    a, b = register(), register()
    a.post("/api/friends", json={"user_id": b.user["id"]})
    assert [f["id"] for f in a.get("/api/friends").json()["outgoing"]] == [b.user["id"]]
    assert [f["id"] for f in b.get("/api/friends").json()["incoming"]] == [a.user["id"]]
    assert b.get("/api/notifications").json()[0]["kind"] == "friend_request"
    # Повторний запит з будь-якого боку — та сама пара, тому конфлікт.
    assert b.post("/api/friends", json={"user_id": a.user["id"]}).status_code == 409
    assert a.post(f"/api/friends/{b.user['id']}/accept").status_code == 404  # власний запит не приймають
    b.post(f"/api/friends/{a.user['id']}/accept")
    assert a.get(f"/api/users/{b.user['id']}").json()["friendship"] == "friends"
    assert a.delete(f"/api/friends/{b.user['id']}").status_code == 204
    assert a.get("/api/friends").json() == {"friends": [], "incoming": [], "outgoing": []}


def test_messages_only_between_friends():
    a, b = register(), register()
    assert a.post(f"/api/messages/{b.user['id']}", json={"body": "Привіт"}).status_code == 403
    befriend(a, b)
    assert a.post(f"/api/messages/{b.user['id']}", json={"body": "Привіт"}).status_code == 201
    assert b.get("/api/notifications/unread").json()["messages"] == 1
    dialog = b.get(f"/api/messages/{a.user['id']}").json()
    assert [m["body"] for m in dialog["messages"]] == ["Привіт"]
    assert b.get("/api/notifications/unread").json()["messages"] == 1  # GET нічого не змінює
    last_id = dialog["messages"][-1]["id"]
    assert b.post(f"/api/messages/{a.user['id']}/read", json={"up_to_id": last_id}).status_code == 204
    assert b.get("/api/notifications/unread").json()["messages"] == 0
    dialogs = b.get("/api/messages").json()
    assert dialogs[0]["user"]["id"] == a.user["id"] and dialogs[0]["can_write"] is True


def test_read_marker_covers_only_seen_messages():
    """FR-13: повідомлення, що прийшло після завантаження діалогу, лишається непрочитаним."""
    a, b = register(), register()
    befriend(a, b)
    first = a.post(f"/api/messages/{b.user['id']}", json={"body": "Перше"}).json()["id"]
    a.post(f"/api/messages/{b.user['id']}", json={"body": "Друге"})  # b його ще не бачив
    b.post(f"/api/messages/{a.user['id']}/read", json={"up_to_id": first})
    assert b.get("/api/notifications/unread").json()["messages"] == 1
    # Власні вихідні повідомлення не стають «прочитаними» від мого ж POST.
    a.post(f"/api/messages/{b.user['id']}/read", json={"up_to_id": first + 10})
    assert sql("SELECT count(*) FROM messages WHERE sender_id = %s AND read_at IS NOT NULL", a.user["id"])[0][0] == 1


def test_mark_read_needs_csrf_token():
    a, b = register(), register()
    befriend(a, b)
    a.post(f"/api/messages/{b.user['id']}", json={"body": "Привіт"})
    del b.headers["X-CSRF-Token"]
    assert b.post(f"/api/messages/{a.user['id']}/read", json={"up_to_id": 1}).status_code == 403


def test_parallel_friend_accept_creates_one_notification():
    """Два одночасні «Прийняти» з різних вкладок: дружба одна, сповіщення одне.

    Окрема транзакція тримає блокування рядка дружби, поки обидва запити не дійдуть до UPDATE.
    Після ROLLBACK перший запит приймає дружбу, а другий бачить status = 'accepted' і отримує 404.
    """
    a, b = register(), register()
    a.post("/api/friends", json={"user_id": b.user["id"]})
    low, high = sorted((a.user["id"], b.user["id"]))
    accept = lambda: b.post(f"/api/friends/{a.user['id']}/accept").status_code  # noqa: E731

    with psycopg.connect(TEST_DB_URL) as conn:
        conn.execute("SELECT 1 FROM friendships WHERE user_low_id = %s AND user_high_id = %s FOR UPDATE", (low, high))
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(accept) for _ in range(2)]
            time.sleep(1)  # обидва запити вже чекають на блокування
            conn.rollback()
            codes = sorted(f.result() for f in futures)
    assert codes == [200, 404]
    rows = sql("SELECT count(*) FROM notifications WHERE user_id = %s AND kind = 'friend_accepted'", a.user["id"])
    assert rows[0][0] == 1


def test_dialog_is_private():
    a, b, outsider = register(), register(), register()
    befriend(a, b)
    a.post(f"/api/messages/{b.user['id']}", json={"body": "Секрет"})
    # Сторонній бачить лише власні повідомлення з людиною, тобто нічого.
    assert outsider.get(f"/api/messages/{a.user['id']}").json()["messages"] == []
    assert outsider.get("/api/messages").json() == []


def test_message_validation():
    a, b = register(), register()
    befriend(a, b)
    assert a.post(f"/api/messages/{b.user['id']}", json={"body": "   "}).status_code == 422


def test_mark_notifications_read():
    a, b = register(), register()
    a.post("/api/friends", json={"user_id": b.user["id"]})
    assert b.get("/api/notifications/unread").json()["notifications"] == 1
    assert b.post("/api/notifications/read").status_code == 204
    assert b.get("/api/notifications/unread").json()["notifications"] == 0


def test_admin_routes_need_admin_role():
    user = register()
    assert user.get("/api/admin/stats").status_code == 403


def test_admin_stats_and_users():
    admin = make_admin(register())
    stats = admin.get("/api/admin/stats").json()
    assert stats["users_total"] >= 8
    users = admin.get("/api/admin/users", params={"q": "demo.linkup"}).json()
    assert len(users) == 8


def test_admin_blocks_user_and_ends_sessions():
    admin = make_admin(register())
    victim = register()
    assert admin.patch(f"/api/admin/users/{victim.user['id']}", json={"is_blocked": True}).status_code == 200
    assert victim.get("/api/me").status_code == 401
    assert sql("SELECT count(*) FROM sessions WHERE user_id = %s", victim.user["id"]) == [(0,)]
    other_admin = make_admin(register())
    assert admin.patch(f"/api/admin/users/{other_admin.user['id']}", json={"is_blocked": True}).status_code == 409


def test_admin_catalog():
    admin = make_admin(register())
    created = admin.post("/api/admin/interests", json={"name": "Скелелазіння"})
    assert created.status_code == 201
    item_id = created.json()["id"]
    assert admin.post("/api/admin/interests", json={"name": "Скелелазіння"}).status_code == 409
    assert admin.patch(f"/api/admin/interests/{item_id}", json={"name": "Боулдеринг"}).json()["name"] == "Боулдеринг"
    assert admin.delete(f"/api/admin/interests/{item_id}").status_code == 204
    assert admin.delete("/api/admin/categories/4").status_code == 409  # категорію використовують активності
    assert admin.post("/api/admin/users", json={"name": "Не довідник"}).status_code == 422


def test_admin_deletes_activity():
    admin = make_admin(register())
    activity_id = sql("INSERT INTO activities (host_id, category_id, district_id, title, location, starts_at, "
                      "max_participants) VALUES (2, 1, 4, 'На видалення', 'Парк', now() + interval '1 day', 4) "
                      "RETURNING id")[0][0]
    assert admin.delete(f"/api/admin/activities/{activity_id}").status_code == 204
    assert sql("SELECT count(*) FROM activities WHERE id = %s", activity_id) == [(0,)]
