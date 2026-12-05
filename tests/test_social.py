"""Друзі, особисті повідомлення, сповіщення й адмінпанель."""

from .conftest import make_admin, register, sql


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
    assert b.get("/api/notifications/unread").json()["messages"] == 0  # прочитано
    dialogs = b.get("/api/messages").json()
    assert dialogs[0]["user"]["id"] == a.user["id"] and dialogs[0]["can_write"] is True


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
