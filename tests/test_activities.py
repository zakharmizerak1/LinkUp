"""Активності: CRUD, пошук, приватність місця зустрічі, заявки та атомарне прийняття."""

from concurrent.futures import ThreadPoolExecutor

from .conftest import future_activity, login, register, sql


def create(client, **fields) -> int:
    response = client.post("/api/activities", json=future_activity(**fields))
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_create_and_read_activity(host):
    activity_id = create(host)
    detail = host.get(f"/api/activities/{activity_id}").json()
    assert detail["title"] == "Тестова прогулянка"
    assert detail["my_role"] == "host"
    assert detail["location"] == "Площа Ринок, 1"
    assert detail["point"]["exact"] is True
    assert detail["free_places"] == 2


def test_activity_in_the_past_is_rejected(host):
    response = host.post("/api/activities", json=future_activity(starts_at="2020-01-01T10:00:00+02:00"))
    assert response.status_code == 422
    assert "starts_at" in response.json()["fields"]


def test_unknown_category_is_rejected_by_foreign_key(host):
    response = host.post("/api/activities", json=future_activity(category_id=9999))
    assert response.status_code == 422


def test_guest_sees_district_center_not_exact_place(host, guest):
    activity_id = create(host)
    detail = guest.get(f"/api/activities/{activity_id}").json()
    assert detail["location"] is None
    assert detail["point"] == {"lat": 49.841, "lon": 24.031, "exact": False}
    assert detail["participants"] == []


def test_search_filters(guest):
    items = guest.get("/api/activities", params={"category_id": 5}).json()["items"]
    assert items and all(item["category_id"] == 5 for item in items)
    items = guest.get("/api/activities", params={"district_id": 4}).json()["items"]
    assert items and all(item["district_id"] == 4 for item in items)
    items = guest.get("/api/activities", params={"q": "ігри"}).json()["items"]
    assert [item["title"] for item in items] == ["Настільні ігри в кав'ярні"]


def test_search_hides_completed_and_past(guest):
    titles = [item["title"] for item in guest.get("/api/activities", params={"limit": 50}).json()["items"]]
    assert "Фотопрогулянка на Високий замок" not in titles


def test_search_text_is_not_a_pattern(guest):
    """Символи % і _ шукаються буквально, а не як шаблон LIKE."""
    assert guest.get("/api/activities", params={"q": "%"}).json()["items"] == []


def test_only_host_can_change_activity(host):
    activity_id = create(host)
    stranger = register()
    assert stranger.put(f"/api/activities/{activity_id}", json=future_activity(title="Чуже")).status_code == 403
    assert stranger.delete(f"/api/activities/{activity_id}").status_code == 403
    assert host.put(f"/api/activities/{activity_id}", json=future_activity(title="Нова назва")).status_code == 200
    assert host.delete(f"/api/activities/{activity_id}").status_code == 204
    assert host.get(f"/api/activities/{activity_id}").status_code == 404


def test_complete_only_after_start(host):
    activity_id = create(host)
    member = register()
    member.post(f"/api/activities/{activity_id}/requests", json={"message": ""})
    assert host.post(f"/api/activities/{activity_id}/complete").status_code == 409
    sql("UPDATE activities SET starts_at = now() - interval '1 hour' WHERE id = %s", activity_id)
    assert host.post(f"/api/activities/{activity_id}/complete").json() == {"status": "completed"}
    # FR-09: заявка, що чекала рішення, скасована разом із завершенням плану.
    assert sql("SELECT status FROM join_requests WHERE activity_id = %s", activity_id) == [("cancelled",)]


def test_request_flow_and_location_privacy(host):
    activity_id = create(host)
    member = register()
    response = member.post(f"/api/activities/{activity_id}/requests", json={"message": "Хочу з вами"})
    assert response.status_code == 201
    request_id = response.json()["id"]
    assert member.get(f"/api/activities/{activity_id}").json()["location"] is None

    requests = host.get(f"/api/activities/{activity_id}/requests").json()
    assert [r["message"] for r in requests] == ["Хочу з вами"]
    assert member.get(f"/api/activities/{activity_id}/requests").status_code == 403

    assert host.patch(f"/api/requests/{request_id}", json={"status": "accepted"}).status_code == 200
    detail = member.get(f"/api/activities/{activity_id}").json()
    assert detail["my_role"] == "accepted"
    assert detail["location"] == "Площа Ринок, 1"
    assert detail["point"]["exact"] is True


def test_request_rules(host):
    activity_id = create(host)
    member = register()
    assert host.post(f"/api/activities/{activity_id}/requests", json={}).status_code == 409  # власна активність
    assert member.post(f"/api/activities/{activity_id}/requests", json={}).status_code == 201
    assert member.post(f"/api/activities/{activity_id}/requests", json={}).status_code == 409  # повторна


def test_cancel_and_apply_again(host):
    activity_id = create(host)
    member = register()
    member.post(f"/api/activities/{activity_id}/requests", json={})
    assert member.delete(f"/api/activities/{activity_id}/requests/mine").status_code == 204
    assert member.post(f"/api/activities/{activity_id}/requests", json={}).json()["status"] == "pending"


def test_rejected_user_cannot_reapply(host):
    activity_id = create(host)
    member = register()
    request_id = member.post(f"/api/activities/{activity_id}/requests", json={}).json()["id"]
    host.patch(f"/api/requests/{request_id}", json={"status": "rejected"})
    assert member.post(f"/api/activities/{activity_id}/requests", json={}).status_code == 409


def test_only_host_decides(host):
    activity_id = create(host)
    member = register()
    request_id = member.post(f"/api/activities/{activity_id}/requests", json={}).json()["id"]
    assert member.patch(f"/api/requests/{request_id}", json={"status": "accepted"}).status_code == 403


def test_no_accept_over_capacity(host):
    activity_id = create(host, max_participants=2)  # організатор + 1 місце
    first, second = register(), register()
    first_id = first.post(f"/api/activities/{activity_id}/requests", json={}).json()["id"]
    second_id = second.post(f"/api/activities/{activity_id}/requests", json={}).json()["id"]
    assert host.patch(f"/api/requests/{first_id}", json={"status": "accepted"}).status_code == 200
    assert host.patch(f"/api/requests/{second_id}", json={"status": "accepted"}).status_code == 409
    assert register().post(f"/api/activities/{activity_id}/requests", json={}).status_code == 409


def test_cannot_shrink_below_accepted(host):
    activity_id = create(host, max_participants=3)
    member = register()
    request_id = member.post(f"/api/activities/{activity_id}/requests", json={}).json()["id"]
    host.patch(f"/api/requests/{request_id}", json={"status": "accepted"})
    # 1 прийнятий учасник уміщається в 2 місця (разом з організатором).
    response = host.put(f"/api/activities/{activity_id}", json=future_activity(max_participants=2))
    assert response.status_code == 200
    sql("INSERT INTO join_requests (activity_id, user_id, status, decided_at) VALUES (%s, 3, 'accepted', now())",
        activity_id)
    response = host.put(f"/api/activities/{activity_id}", json=future_activity(max_participants=2))
    assert response.status_code == 409


def test_last_place_is_given_only_once():
    """Дві паралельні спроби прийняти заявки на останнє місце: успішна рівно одна."""
    host = register()
    activity_id = create(host, max_participants=2)
    request_ids = [register().post(f"/api/activities/{activity_id}/requests", json={}).json()["id"]
                   for _ in range(2)]
    # Організатор відкриває дві сесії (наприклад, телефон і ноутбук).
    tabs = [login(host.email, "correct-horse-1") for _ in range(2)]

    def accept(pair):
        tab, request_id = pair
        return tab.patch(f"/api/requests/{request_id}", json={"status": "accepted"}).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        codes = sorted(pool.map(accept, zip(tabs, request_ids)))
    assert codes == [200, 409]
    assert sql("SELECT free_places FROM v_activity_capacity WHERE activity_id = %s", activity_id) == [(0,)]


def test_my_activities(host):
    activity_id = create(host)
    member = register()
    member.post(f"/api/activities/{activity_id}/requests", json={})
    assert [a["id"] for a in host.get("/api/my/activities").json()["hosting"]] == [activity_id]
    joined = member.get("/api/my/activities").json()["joined"]
    assert [(a["id"], a["my_role"]) for a in joined] == [(activity_id, "pending")]


def test_trigger_notification_reaches_host_and_member(host):
    activity_id = create(host)
    member = register()
    request_id = member.post(f"/api/activities/{activity_id}/requests", json={}).json()["id"]
    assert host.get("/api/notifications").json()[0]["kind"] == "new_request"
    host.patch(f"/api/requests/{request_id}", json={"status": "accepted"})
    notification = member.get("/api/notifications").json()[0]
    assert notification["kind"] == "request_accepted"
    assert notification["activity"]["id"] == activity_id
