"""FR-044 / AUTH-12: an administrator can suspend and restore an account.

A suspended account cannot sign in or keep using an existing session; only admins can change status,
not for themselves or for other admins, and every change is audited with a reason.
"""
from sqlalchemy import select

from app.models import User, account_actions

from .conftest import PASSWORD, auth, login, register


def make_admin(client, email="boss@example.com"):
    token = register(client, email, "Адмін")
    with client.session_factory() as db:
        db.scalar(select(User).where(User.email == email)).role = "admin"
        db.commit()
    return token


def user_id(client, token):
    return client.get("/api/me", headers=auth(token)).json()["id"]


def set_status(client, admin, uid, status, reason="Порушення правил"):
    return client.patch(f"/api/admin/users/{uid}/status", headers=auth(admin), json={"status": status, "reason": reason})


def test_suspension_revokes_sessions_blocks_login_and_is_audited(client):
    admin = make_admin(client)
    victim = register(client, "member@example.com", "Учасник")
    vid = user_id(client, victim)
    response = set_status(client, admin, vid, "suspended")
    assert response.status_code == 200 and response.json() == {"id": vid, "status": "suspended"}
    assert client.get("/api/me", headers=auth(victim)).status_code == 401
    denied = client.post("/api/auth/login", json={"email": "member@example.com", "password": PASSWORD})
    assert denied.status_code == 403 and denied.json()["code"] == "account_suspended"
    wrong = client.post("/api/auth/login", json={"email": "member@example.com", "password": "wrong-password"})
    assert wrong.status_code == 401, "status is revealed only after the correct password"
    assert set_status(client, admin, vid, "active", "Апеляцію задоволено").status_code == 200
    assert login(client, "member@example.com")
    log = client.get("/api/admin/account-actions", headers=auth(admin)).json()
    assert [row["action"] for row in log["items"]] == ["restore", "suspend"]
    with client.session_factory() as db:
        assert db.scalar(select(account_actions.c.reason).order_by(account_actions.c.id)) == "Порушення правил"


def test_only_admins_change_status_and_not_for_admins_or_self(client):
    admin = make_admin(client)
    other_admin = make_admin(client, "second@example.com")
    member = register(client, "member@example.com", "Учасник")
    mid = user_id(client, member)
    assert set_status(client, member, user_id(client, admin), "suspended").status_code == 403
    assert set_status(client, admin, user_id(client, admin), "suspended").json()["code"] == "self_action"
    assert set_status(client, admin, user_id(client, other_admin), "suspended").status_code == 409
    assert set_status(client, admin, 999999, "suspended").status_code == 404
    assert set_status(client, admin, mid, "active").status_code == 409, "already active"
    assert set_status(client, admin, mid, "suspended", "   ").status_code == 422
    assert client.get("/api/admin/account-actions", headers=auth(member)).status_code == 403
