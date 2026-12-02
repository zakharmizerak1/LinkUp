"""Stage D regressions: bounded list responses, direct-link 404s and IDOR on the engagement API."""
from datetime import timedelta

from sqlalchemy import select

from app import main
from app.database import utc_now
from app.models import Activity, User

from .conftest import auth, create_activity, register


def me_id(client, token):
    return client.get("/api/me", headers=auth(token)).json()["id"]


def test_legacy_list_mode_is_bounded(client, monkeypatch):
    monkeypatch.setattr(main.ListPage, "LEGACY_MAX", 3)
    host = register(client, "host@example.com", "Організатор")
    for i in range(5):
        create_activity(client, host, title=f"План {i}")
    assert len(client.get("/api/activities").json()) == 3, "no list response is unbounded"
    paged = client.get("/api/activities", params={"limit": 50}).json()
    assert len(paged["items"]) == 5 and paged["next_offset"] is None


def test_bad_direct_links_render_the_not_found_shell(client):
    for path in ("/activities/0", "/activities/abc", "/activities/-1", "/activities/99999999999"):
        response = client.get(path)
        assert response.status_code == 404, path
        assert response.headers["content-type"].startswith("text/html"), path
    assert client.get("/activities/1").status_code == 200


def test_notifications_and_reports_are_private_to_their_owner(client):
    host = register(client, "host@example.com", "Організатор")
    guest = register(client, "guest@example.com", "Гість")
    other = register(client, "other@example.com", "Сторонній")
    activity = create_activity(client, host)
    client.post(f"/api/activities/{activity['id']}/requests", headers=auth(guest), json={"message": "Можна?"})
    host_events = client.get("/api/notifications", headers=auth(host)).json()["items"]
    assert host_events, "the host is notified about the request"
    event_id = host_events[0]["event_id"]
    assert client.patch(f"/api/notifications/{event_id}", headers=auth(other), json={"read": True}).status_code == 404
    assert client.get("/api/notifications", headers=auth(other)).json()["items"] == []
    report = client.post("/api/reports", headers=auth(guest), json={"target_activity_id": activity["id"], "reason": "Спам"})
    assert report.status_code == 201
    assert client.get("/api/me/reports", headers=auth(other)).json()["items"] == []
    assert client.get("/api/admin/reports", headers=auth(other)).status_code == 403
    decision = {"status": "in_review", "reason": "x"}
    assert client.patch(f"/api/admin/reports/{report.json()['id']}", headers=auth(host), json=decision).status_code == 403


def test_reviews_need_shared_completed_activity_and_respect_blocks(client):
    host = register(client, "host@example.com", "Організатор")
    member = register(client, "member@example.com", "Учасник")
    outsider = register(client, "outsider@example.com", "Сторонній")
    activity = create_activity(client, host)
    aid = activity["id"]
    req = client.post(f"/api/activities/{aid}/requests", headers=auth(member), json={"message": ""}).json()
    client.patch(f"/api/requests/{req['id']}", headers=auth(host), json={"status": "accepted"})
    host_id = me_id(client, host)
    onboarding = {"name": "Організатор", "birth_date": "1995-01-01", "interest_ids": [1]}
    assert client.put("/api/me/onboarding", headers=auth(host), json=onboarding).status_code == 200
    early = client.post(f"/api/activities/{aid}/reviews", headers=auth(member), json={"subject_id": host_id, "rating": 5})
    assert early.status_code == 409, "not before completion"
    with client.session_factory() as db:
        db.get(Activity, aid).starts_at = utc_now() - timedelta(hours=1)
        db.commit()
    assert client.post(f"/api/activities/{aid}/complete", headers=auth(host)).status_code == 204
    outsider_try = client.post(f"/api/activities/{aid}/reviews", headers=auth(outsider), json={"subject_id": host_id, "rating": 1})
    assert outsider_try.status_code in (404, 409), "outsiders cannot review"
    ok = client.post(f"/api/activities/{aid}/reviews", headers=auth(member), json={"subject_id": host_id, "rating": 4})
    assert ok.status_code == 201
    assert client.get(f"/api/users/{host_id}/reviews", headers=auth(outsider)).json()["items"]
    assert client.put(f"/api/me/blocks/{me_id(client, outsider)}", headers=auth(host)).status_code == 204
    assert client.get(f"/api/users/{host_id}/reviews", headers=auth(outsider)).status_code == 404, "blocked readers see nothing"
    with client.session_factory() as db:
        assert db.scalar(select(User.status).where(User.id == host_id)) == "active"
