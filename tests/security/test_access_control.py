"""Negative authorization tests (OWASP API1 BOLA, API5 BFLA, A01 Broken Access Control).

These describe behaviour that is already correct and must stay correct after the PostgreSQL migration.
"""
import base64
import json
from datetime import timedelta

import pytest

import app.main as main

from .conftest import activity_payload, auth, register

PROTECTED = [
    ("get", "/api/me"),
    ("put", "/api/me"),
    ("post", "/api/auth/logout"),
    ("post", "/api/activities"),
    ("put", "/api/activities/1"),
    ("delete", "/api/activities/1"),
    ("post", "/api/activities/1/requests"),
    ("patch", "/api/requests/1"),
    ("get", "/api/my/activities"),
    ("get", "/api/my/requests"),
    ("get", "/api/chats"),
    ("get", "/api/chats/1/messages"),
    ("post", "/api/chats/1/messages"),
    ("get", "/api/admin/overview"),
    ("get", "/api/admin/users"),
    ("get", "/api/admin/activities"),
    ("delete", "/api/admin/activities/1"),
]


@pytest.mark.parametrize("method,path", PROTECTED)
@pytest.mark.parametrize("header", [None, "Bearer", "Bearer not-a-token", "Basic abc", "Bearer a.b.c"])
def test_protected_routes_reject_missing_or_malformed_tokens(client, method, path, header):
    headers = {"Authorization": header} if header else {}
    response = client.request(method.upper(), path, headers=headers, json={})
    assert response.status_code == 401


def test_tampered_signature_and_forged_payload_are_rejected(client):
    token = register(client, "alice@example.com")
    payload, signature = token.split(".")
    assert client.get("/api/me", headers=auth(f"{payload}.{'0' * len(signature)}")).status_code == 401
    forged = base64.urlsafe_b64encode(json.dumps({"sub": 1, "ver": 0, "exp": 9999999999}).encode()).decode().rstrip("=")
    assert client.get("/api/me", headers=auth(f"{forged}.{signature}")).status_code == 401


def test_expired_token_is_rejected(client, monkeypatch):
    token = register(client, "alice@example.com")
    real_datetime = main.datetime

    class Future(real_datetime):
        @classmethod
        def now(cls, tz=None):
            return real_datetime.now(tz) + timedelta(hours=13)

    monkeypatch.setattr(main, "datetime", Future)
    assert client.get("/api/me", headers=auth(token)).status_code == 401


def test_logout_revokes_token(client):
    token = register(client, "alice@example.com")
    assert client.post("/api/auth/logout", headers=auth(token)).status_code == 200
    assert client.get("/api/me", headers=auth(token)).status_code == 401
    assert client.post("/api/activities", headers=auth(token), json=activity_payload()).status_code == 401


def test_only_host_can_edit_or_delete_activity(client, world):
    aid = world["activity"]["id"]
    for actor in ("member", "pending", "outsider"):
        assert client.put(f"/api/activities/{aid}", headers=auth(world[actor]), json=activity_payload(title="Захоплено")).status_code == 403
        assert client.delete(f"/api/activities/{aid}", headers=auth(world[actor])).status_code == 403
    assert client.get(f"/api/activities/{aid}").json()["title"] == "Футбол у парку"


@pytest.mark.parametrize("actor", ["member", "pending", "outsider"])
@pytest.mark.parametrize("status", ["accepted", "rejected"])
def test_only_host_can_decide_join_requests(client, world, actor, status):
    rid = world["pending_request_id"]
    assert client.patch(f"/api/requests/{rid}", headers=auth(world[actor]), json={"status": status}).status_code == 403
    host_view = client.get(f"/api/activities/{world['activity']['id']}", headers=auth(world["host"])).json()
    assert next(r for r in host_view["requests"] if r["id"] == rid)["status"] == "pending"


def test_request_status_accepts_only_exact_values(client, world):
    rid = world["pending_request_id"]
    for value in ["accepted ", "ACCEPTED", "pending", "", "accepted' OR '1'='1"]:
        response = client.patch(f"/api/requests/{rid}", headers=auth(world["host"]), json={"status": value})
        assert response.status_code == 400


@pytest.mark.parametrize("actor", ["pending", "outsider"])
def test_non_participants_cannot_read_or_write_group_chat(client, world, actor):
    cid = world["conversation_id"]
    assert client.get(f"/api/chats/{cid}/messages", headers=auth(world[actor])).status_code == 404
    assert client.post(f"/api/chats/{cid}/messages", headers=auth(world[actor]), json={"body": "Привіт"}).status_code == 404
    assert all(c["conversation_id"] != cid for c in client.get("/api/chats", headers=auth(world[actor])).json())


def test_rejected_applicant_has_no_chat_access(client, world):
    host, pending = world["host"], world["pending"]
    assert client.patch(f"/api/requests/{world['pending_request_id']}", headers=auth(host), json={"status": "rejected"}).status_code == 200
    assert client.get(f"/api/chats/{world['conversation_id']}/messages", headers=auth(pending)).status_code == 404


def test_chat_ids_cannot_be_enumerated(client, world):
    for cid in range(1, 20):
        assert client.get(f"/api/chats/{cid}/messages", headers=auth(world["outsider"])).status_code == 404


def test_message_sender_cannot_be_spoofed(client, world):
    cid = world["conversation_id"]
    response = client.post(f"/api/chats/{cid}/messages", headers=auth(world["member"]), json={"body": "Я тут", "sender_id": 1})
    assert response.status_code == 201
    assert response.json()["sender"]["name"] == "Учасник"


def test_host_only_fields_hidden_from_others(client, world):
    aid = world["activity"]["id"]
    for actor in ("member", "pending", "outsider"):
        assert "requests" not in client.get(f"/api/activities/{aid}", headers=auth(world[actor])).json()
    assert "requests" not in client.get(f"/api/activities/{aid}").json()
    assert "requests" in client.get(f"/api/activities/{aid}", headers=auth(world["host"])).json()


def test_my_lists_are_scoped_to_caller(client, world):
    assert client.get("/api/my/activities", headers=auth(world["outsider"])).json() == []
    assert client.get("/api/my/requests", headers=auth(world["outsider"])).json() == []
    member_requests = client.get("/api/my/requests", headers=auth(world["member"])).json()
    assert len(member_requests) == 1 and member_requests[0]["status"] == "accepted"


def test_host_cannot_join_own_activity_and_duplicates_are_rejected(client, world):
    aid = world["activity"]["id"]
    assert client.post(f"/api/activities/{aid}/requests", headers=auth(world["host"]), json={}).status_code == 400
    assert client.post(f"/api/activities/{aid}/requests", headers=auth(world["pending"]), json={}).status_code == 409


@pytest.mark.parametrize("path", ["/api/admin/overview", "/api/admin/users", "/api/admin/activities"])
def test_regular_user_cannot_use_admin_api(client, world, path):
    assert client.get(path, headers=auth(world["host"])).status_code == 403


def test_regular_user_cannot_admin_delete(client, world):
    aid = world["activity"]["id"]
    assert client.delete(f"/api/admin/activities/{aid}", headers=auth(world["outsider"])).status_code == 403
    assert client.get(f"/api/activities/{aid}").status_code == 200


def test_role_cannot_be_escalated_through_registration_or_profile(client):
    main._attempts.clear()
    response = client.post("/api/auth/register", json={"name": "Хакер", "email": "x@example.com", "password": "password123", "role": "admin", "token_version": -1})
    assert response.status_code == 201 and response.json()["user"]["role"] == "user"
    token = response.json()["token"]
    updated = client.put("/api/me", headers=auth(token), json={"name": "Хакер", "role": "admin", "email": "admin@example.com", "id": 1})
    assert updated.status_code == 200
    assert updated.json()["role"] == "user" and updated.json()["email"] == "x@example.com"
    assert client.get("/api/admin/overview", headers=auth(token)).status_code == 403


def test_activity_host_cannot_be_reassigned_via_payload(client, world):
    aid = world["activity"]["id"]
    response = client.put(f"/api/activities/{aid}", headers=auth(world["host"]), json=activity_payload(host_id=999, id=555))
    assert response.status_code == 200
    assert response.json()["id"] == aid and response.json()["host"]["name"] == "Організатор"
