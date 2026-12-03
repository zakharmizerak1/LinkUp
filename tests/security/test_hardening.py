"""Authentication, input, header and data-exposure checks.

Tests marked `xfail(strict=True)` document vulnerabilities confirmed in docs/security/SECURITY_AUDIT.md.
They are expected to fail today. When a fix lands they will XPASS and fail the run on purpose:
remove the marker then, so the test becomes a permanent regression guard.
"""
from datetime import timedelta

import pytest
from sqlalchemy import text

import app.main as main
from app.models import Activity

from .conftest import PASSWORD, activity_payload, auth, create_activity, register, reset_limits, utc_now


def vuln(sec_id, reason):
    return pytest.mark.xfail(strict=True, reason=f"{sec_id}: {reason}")


# --- Passwords, login and rate limiting -------------------------------------------------------

def test_password_is_stored_as_salted_argon2id_hash(client):
    register(client, "alice@example.com")
    register(client, "bob@example.com")
    with client.session_factory() as db:
        hashes = [row[0] for row in db.execute(text("SELECT password_hash FROM users ORDER BY id"))]
    assert all(h.startswith("$argon2id$v=19$m=19456,t=2,p=1$") and PASSWORD not in h for h in hashes)
    assert hashes[0] != hashes[1]


def test_login_error_is_identical_for_unknown_email_and_wrong_password(client):
    register(client, "alice@example.com")
    reset_limits(client)
    wrong_password = client.post("/api/auth/login", json={"email": "alice@example.com", "password": "wrong-password"})
    unknown_email = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "wrong-password"})
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()


def test_login_is_rate_limited(client):
    for _ in range(8):
        assert client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "wrong"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "wrong"}).status_code == 429


def test_password_policy_bounds(client):
    for password in ["short", "x" * 129]:
        response = client.post("/api/auth/register", json={"name": "Тест", "email": "p@example.com", "password": password})
        assert response.status_code == 422


def test_auth_responses_never_contain_password_hash(client):
    reset_limits(client)
    body = client.post("/api/auth/register", json={"name": "Аліса", "email": "alice@example.com", "password": PASSWORD}).text
    assert "argon2" not in body and "password" not in body.lower()
    reset_limits(client)
    body = client.post("/api/auth/login", json={"email": "alice@example.com", "password": PASSWORD}).text
    assert "argon2" not in body and "pbkdf2" not in body


def test_registration_does_not_reveal_existing_accounts(client):
    """SEC-007 закрито (Q02): однакова відповідь 202 без сесії для наявної й нової адреси."""
    register(client, "alice@example.com")
    reset_limits(client)
    existing = client.post("/api/auth/register", json={"name": "Інша", "email": "alice@example.com", "password": PASSWORD})
    fresh = client.post("/api/auth/register", json={"name": "Нова", "email": "new@example.com", "password": PASSWORD})
    assert existing.status_code == fresh.status_code == 202
    assert existing.json() == fresh.json() and "зареєстрована" not in existing.text
    assert set(existing.cookies) == set(fresh.cookies)


def test_rate_limit_does_not_lock_out_other_accounts(client):
    register(client, "alice@example.com")
    reset_limits(client)
    for i in range(8):
        client.post("/api/auth/login", json={"email": f"u{i}@example.com", "password": "wrong"})
    assert client.post("/api/auth/login", json={"email": "alice@example.com", "password": PASSWORD}).status_code == 200


def test_validation_errors_do_not_echo_password(client):
    response = client.post("/api/auth/register", json={"name": "Тест", "email": "p@example.com", "password": "Secr3t!"})
    assert response.status_code == 422
    assert "Secr3t!" not in response.text


# --- Public data exposure ---------------------------------------------------------------------

def test_public_profile_exposes_only_public_fields(client):
    alice = register(client, "alice@example.com", "Аліса")
    assert client.put("/api/me/onboarding", headers=auth(alice), json={
        "name": "Аліса", "birth_date": "2000-01-01",
    }).status_code == 200
    bob = register(client, "bob@example.com", "Боб")
    profile = client.get("/api/users/1", headers=auth(bob)).json()
    assert set(profile) == {"id", "name", "bio", "age", "district_id", "review_count", "average_rating", "avatar_url"}


def test_public_activity_never_exposes_contact_data(client, world):
    for body in (client.get("/api/activities").text, client.get(f"/api/activities/{world['activity']['id']}").text):
        assert "@example.com" not in body and "pbkdf2" not in body and "token" not in body


def test_anonymous_visitor_does_not_see_participants(client, world):
    data = client.get(f"/api/activities/{world['activity']['id']}").json()
    assert data["participants"] == [] and data["host"]["id"]


def test_profiles_require_authentication(client):
    register(client, "alice@example.com")
    client.cookies.clear()
    assert client.get("/api/users/1").status_code == 401


# --- Input validation and business rules ------------------------------------------------------

@pytest.mark.parametrize("field", ["name", "title", "city"])
def test_whitespace_only_required_fields_are_rejected(client, field):
    if field == "name":
        reset_limits(client)
        response = client.post("/api/auth/register", json={"name": "    ", "email": "ws@example.com", "password": PASSWORD})
    else:
        token = register(client, "host@example.com")
        response = client.post("/api/activities", headers=auth(token), json=activity_payload(**{field: "    "}))
    assert response.status_code == 422


def test_search_query_length_is_bounded(client):
    assert client.get("/api/activities", params={"q": "a" * 5000}).status_code == 422


def test_timezone_offset_is_respected(client):
    token = register(client, "host@example.com")
    created = create_activity(client, token, starts_at="2030-06-01T10:00:00+03:00")
    assert created["starts_at"].startswith("2030-06-01T07:00")


def test_requests_cannot_be_accepted_after_start(client, world):
    with client.session_factory() as db:
        db.get(Activity, world["activity"]["id"]).starts_at = utc_now() - timedelta(hours=1)
        db.commit()
    response = client.patch(f"/api/requests/{world['pending_request_id']}", headers=auth(world["host"]), json={"status": "accepted"})
    assert response.status_code in (400, 409)


def test_past_activity_cannot_be_revived(client, world):
    aid = world["activity"]["id"]
    with client.session_factory() as db:
        db.get(Activity, aid).starts_at = utc_now() - timedelta(days=1)
        db.commit()
    response = client.put(f"/api/activities/{aid}", headers=auth(world["host"]), json=activity_payload())
    assert response.status_code in (400, 409)


def test_chat_messages_are_rate_limited(client, world):
    codes = [client.post(f"/api/chats/{world['conversation_id']}/messages", headers=auth(world["member"]), json={"body": f"spam {i}"}).status_code for i in range(60)]
    assert 429 in codes


def test_activity_creation_is_rate_limited(client):
    token = register(client, "host@example.com")
    codes = [client.post("/api/activities", headers=auth(token), json=activity_payload(title=f"План {i}")).status_code for i in range(40)]
    assert 429 in codes


def test_message_length_is_bounded(client, world):
    cid = world["conversation_id"]
    assert client.post(f"/api/chats/{cid}/messages", headers=auth(world["member"]), json={"body": "x" * 2001}).status_code == 422
    assert client.post(f"/api/chats/{cid}/messages", headers=auth(world["member"]), json={"body": "   "}).status_code == 422


def test_html_is_stored_as_text_and_served_as_json(client, world):
    payload = '<img src=x onerror="alert(1)"><script>alert(2)</script>'
    cid = world["conversation_id"]
    assert client.post(f"/api/chats/{cid}/messages", headers=auth(world["member"]), json={"body": payload}).status_code == 201
    response = client.get(f"/api/chats/{cid}/messages", headers=auth(world["host"]))
    assert response.headers["content-type"].startswith("application/json")
    assert response.json()[-1]["body"] == payload


def test_sql_metacharacters_in_search_are_harmless(client, world):
    for q in ["' OR 1=1 --", "\"; DROP TABLE users; --", "%' UNION SELECT password_hash FROM users --"]:
        response = client.get("/api/activities", params={"q": q, "city": q})
        assert response.status_code == 200 and response.json() == []
    assert client.get("/api/me", headers=auth(world["host"])).status_code == 200


def test_capacity_is_enforced_sequentially(client):
    host = register(client, "host@example.com")
    activity = create_activity(client, host, max_participants=2)
    first = register(client, "first@example.com")
    second = register(client, "second@example.com")
    r1 = client.post(f"/api/activities/{activity['id']}/requests", headers=auth(first), json={}).json()["id"]
    r2 = client.post(f"/api/activities/{activity['id']}/requests", headers=auth(second), json={}).json()["id"]
    assert client.patch(f"/api/requests/{r1}", headers=auth(host), json={"status": "accepted"}).status_code == 200
    assert client.patch(f"/api/requests/{r2}", headers=auth(host), json={"status": "accepted"}).status_code == 409


# --- HTTP headers -----------------------------------------------------------------------------

@pytest.mark.parametrize("path", ["/", "/explore", "/api/health", "/api/activities", "/static/app.js"])
def test_security_headers_present(client, path):
    headers = client.get(path).headers
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["x-frame-options"] == "DENY"
    assert headers["referrer-policy"] == "strict-origin-when-cross-origin"
    csp = headers["content-security-policy"]
    assert "script-src 'self'" in csp and "frame-ancestors 'none'" in csp and "unsafe-eval" not in csp


def test_api_responses_are_not_cached(client, world):
    assert client.get("/api/me", headers=auth(world["host"])).headers["cache-control"] == "no-store"


def test_cors_is_not_open(client):
    response = client.get("/api/activities", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in response.headers


def test_unknown_or_traversal_paths_return_404(client):
    for path in ["/admin.bak", "/static/..%2Fmain.py", "/.linkup_secret", "/static/%2e%2e/main.py"]:
        assert client.get(path).status_code == 404


@pytest.mark.parametrize("dialect", ["sqlite", "postgresql"])
def test_foreign_keys_enforced_on_app_engine(request, tmp_path, dialect):
    """SEC-019: the application engine must reject orphan rows in an isolated schema."""
    from alembic import command
    from sqlalchemy.exc import IntegrityError
    from app.database import Base, create_database_engine

    if dialect == "sqlite":
        engine = create_database_engine(f"sqlite:///{(tmp_path / 'fk.db').as_posix()}")
        request.addfinalizer(engine.dispose)
        Base.metadata.create_all(engine)
    else:
        engine = request.getfixturevalue("postgres_engine")
        command.upgrade(request.getfixturevalue("alembic_config"), "head")
    with engine.connect() as connection:
        if dialect == "sqlite":
            assert connection.scalar(text("PRAGMA foreign_keys")) == 1
        with pytest.raises(IntegrityError) as caught:
            connection.execute(text(
                "INSERT INTO join_requests (activity_id, user_id, status, message, created_at) "
                "VALUES (-1, -1, 'pending', '', CURRENT_TIMESTAMP)"
            ))
        if dialect == "postgresql":
            assert caught.value.orig.sqlstate == "23503"


def test_geolocation_is_limited_to_own_origin(client):
    """Geolocation works only for LinkUp itself (still behind the browser prompt); camera/mic stay off."""
    policy = client.get("/").headers["Permissions-Policy"]
    directives = {part.split("=")[0].strip(): part.split("=")[1].strip() for part in policy.split(",")}
    assert directives == {"camera": "()", "microphone": "()", "geolocation": "(self)"}
    assert "*" not in policy
