"""Server-side sessions (H-05), CSRF (H-06) and shared rate limits (H-10).

Positive and negative cases for the browser transport (HttpOnly cookie + double-submit token) and the
API-client transport (opaque Bearer token, CSRF-exempt because browsers never attach it cross-site).
"""
from datetime import timedelta

import pytest
from sqlalchemy import text

import app.main as main
from app import security

from .conftest import ORIGIN, PASSWORD, activity_payload, auth, create_activity, login, register, reset_limits, utc_now

S = security.SESSION_COOKIE
C = security.CSRF_COOKIE


def cookie_line(response, name):
    return next(line for line in response.headers.get_list("set-cookie") if line.startswith(f"{name}="))


def plant(client, name, value):
    """Overwrite a cookie in the jar the way a server-set cookie is stored (same domain and path)."""
    domain = next((c.domain for c in client.cookies.jar if c.name == C), "testserver.local")
    client.cookies.set(name, value, domain=domain, path="/")


def browser_login(client, email="alice@example.com"):
    """Log in and keep the session cookie in the jar, exactly like the frontend."""
    response = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return response


# --- Session cookie --------------------------------------------------------------------------

def test_login_sets_httponly_lax_cookie_and_returns_no_token(client):
    register(client, "alice@example.com")
    response = browser_login(client)
    line = cookie_line(response, S).lower()
    assert "httponly" in line and "samesite=lax" in line and "path=/" in line
    assert "secure" not in line  # development over http://; production adds Secure and __Host-
    assert "token" not in response.json()
    csrf_line = cookie_line(response, C).lower()
    assert "httponly" not in csrf_line and "samesite=lax" in csrf_line


def test_production_cookies_are_secure(monkeypatch):
    monkeypatch.setattr(security, "PRODUCTION", True)
    assert security._cookie_options()["secure"] is True


def test_cookie_session_works_end_to_end(client):
    register(client, "alice@example.com")
    browser_login(client)
    assert client.get("/api/me").json()["email"] == "alice@example.com"
    assert client.get("/api/auth/session").json()["authenticated"] is True
    assert client.post("/api/activities", json=activity_payload()).status_code == 201
    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/auth/session").json() == {"authenticated": False, "user": None}


def test_login_rotates_session_and_ignores_planted_cookie(client):
    """Session fixation: a cookie planted before login is revoked, never promoted."""
    register(client, "alice@example.com")
    register(client, "mallory@example.com")
    planted = login(client, "mallory@example.com")
    plant(client, S, planted)
    client.get("/api/auth/session")  # CSRF token bound to the planted session
    response = browser_login(client)
    issued = response.cookies.get(S)
    assert issued and issued != planted
    assert client.get("/api/me", headers=auth(planted)).status_code == 401
    assert client.get("/api/me").json()["email"] == "alice@example.com"


def test_each_login_is_a_new_session(client):
    register(client, "alice@example.com")
    first, second = login(client, "alice@example.com"), login(client, "alice@example.com")
    assert first != second
    assert client.get("/api/me", headers=auth(first)).status_code == 200


def test_logout_revokes_only_the_current_session(client):
    register(client, "alice@example.com")
    phone, laptop = login(client, "alice@example.com"), login(client, "alice@example.com")
    assert client.post("/api/auth/logout", headers=auth(phone)).status_code == 200
    assert client.get("/api/me", headers=auth(phone)).status_code == 401
    assert client.get("/api/me", headers=auth(laptop)).status_code == 200


def test_logout_all_revokes_every_session(client):
    register(client, "alice@example.com")
    phone, laptop = login(client, "alice@example.com"), login(client, "alice@example.com")
    assert client.post("/api/auth/logout-all", headers=auth(laptop)).status_code == 200
    assert client.get("/api/me", headers=auth(phone)).status_code == 401
    assert client.get("/api/me", headers=auth(laptop)).status_code == 401


def test_password_change_revokes_previous_sessions_and_rotates_current(client):
    register(client, "alice@example.com")
    other_device = login(client, "alice@example.com")
    old_cookie = browser_login(client).cookies.get(S)
    bad = client.post("/api/me/password", json={"current_password": "wrong-password", "new_password": "new-password-123"})
    assert bad.status_code == 400
    response = client.post("/api/me/password", json={"current_password": PASSWORD, "new_password": "new-password-123"})
    assert response.status_code == 200
    new_cookie = response.cookies.get(S)
    assert new_cookie and new_cookie != old_cookie
    assert client.get("/api/me", headers=auth(other_device)).status_code == 401
    assert client.get("/api/me", headers=auth(old_cookie)).status_code == 401
    assert client.get("/api/me").status_code == 200  # this browser continues on the rotated session
    reset_limits(client)
    assert client.post("/api/auth/login", json={"email": "alice@example.com", "password": PASSWORD}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "alice@example.com", "password": "new-password-123"}).status_code == 200


def test_new_password_must_respect_policy(client):
    token = register(client, "alice@example.com")
    response = client.post("/api/me/password", headers=auth(token), json={"current_password": PASSWORD, "new_password": "short"})
    assert response.status_code == 422 and PASSWORD not in response.text


def test_sessions_of_deleted_user_stop_working(client):
    token = register(client, "alice@example.com")
    with client.session_factory() as db:
        db.execute(text("DELETE FROM users"))
        db.commit()
    assert client.get("/api/me", headers=auth(token)).status_code == 401


# --- CSRF ------------------------------------------------------------------------------------

def test_cookie_request_without_csrf_header_is_rejected(client):
    register(client, "alice@example.com")
    browser_login(client)
    response = client.post("/api/activities", json=activity_payload(), headers={"X-CSRF-Token": ""})
    assert response.status_code == 403 and response.json()["code"] == "csrf_token"


@pytest.mark.parametrize("origin", ["https://evil.example", "http://testserver.evil.example", "null"])
def test_cross_origin_cookie_request_is_rejected(client, origin):
    register(client, "alice@example.com")
    browser_login(client)
    response = client.post("/api/activities", json=activity_payload(), headers={"Origin": origin})
    assert response.status_code == 403
    assert client.get("/api/my/activities").json() == []


def send_without_origin(client, **headers):
    hooks = client.event_hooks
    client.event_hooks = {"request": [], "response": []}  # the browser_like hook would add Origin
    try:
        return client.post("/api/activities", json=activity_payload(), headers=headers)
    finally:
        client.event_hooks = hooks


def test_missing_origin_falls_back_to_referer(client):
    register(client, "alice@example.com")
    browser_login(client)
    token = client.cookies.get(C)
    assert send_without_origin(client, **{"X-CSRF-Token": token}).status_code == 403
    assert send_without_origin(client, **{"X-CSRF-Token": token, "Referer": "https://evil.example/x"}).status_code == 403
    assert send_without_origin(client, **{"X-CSRF-Token": token, "Referer": f"{ORIGIN}/explore"}).status_code == 201


def test_header_must_equal_cookie(client):
    register(client, "alice@example.com")
    browser_login(client)
    forged = security.issue_csrf(client.cookies.get(S))  # valid MAC, but not the value in the cookie
    response = client.post("/api/activities", json=activity_payload(), headers={"X-CSRF-Token": forged})
    assert response.status_code == 403


def test_csrf_token_from_another_session_is_rejected(client):
    register(client, "alice@example.com")
    browser_login(client)
    anonymous = security.issue_csrf(None)
    plant(client, C, anonymous)
    response = client.post("/api/activities", json=activity_payload(), headers={"X-CSRF-Token": anonymous})
    assert response.status_code == 403


def test_login_and_registration_require_csrf(client):
    """Login CSRF: a hostile page must not sign the victim into the attacker's account."""
    register(client, "alice@example.com")
    body = {"email": "alice@example.com", "password": PASSWORD}
    assert client.post("/api/auth/login", json=body, headers={"Origin": "https://evil.example"}).status_code == 403
    assert client.post("/api/auth/login", json=body, headers={"X-CSRF-Token": "nope"}).status_code == 403
    reg = {"name": "Мелорі", "email": "m@example.com", "password": PASSWORD}
    assert client.post("/api/auth/register", json=reg, headers={"Origin": "https://evil.example"}).status_code == 403


def test_logout_requires_csrf(client):
    register(client, "alice@example.com")
    browser_login(client)
    assert client.post("/api/auth/logout", headers={"Origin": "https://evil.example"}).status_code == 403
    assert client.get("/api/me").status_code == 200


def test_bearer_clients_are_exempt_and_safe_methods_need_no_token(client):
    token = register(client, "alice@example.com")
    client.cookies.clear()
    created = client.post("/api/activities", headers={**auth(token), "Origin": "https://evil.example", "X-CSRF-Token": ""}, json=activity_payload())
    assert created.status_code == 201
    assert client.get("/api/activities").status_code == 200


def test_allowed_origins_can_be_configured(client, monkeypatch):
    monkeypatch.setenv("LINKUP_ALLOWED_ORIGINS", "https://linkup.example")
    register_body = {"name": "Аліса", "email": "alice@example.com", "password": PASSWORD}
    assert client.post("/api/auth/register", json=register_body).status_code == 403  # testserver no longer allowed
    response = client.post("/api/auth/register", json=register_body, headers={"Origin": "https://linkup.example"})
    assert response.status_code == 202


def test_secrets_never_travel_in_bodies(client):
    register(client, "alice@example.com")
    response = browser_login(client)
    session = response.cookies.get(S)
    assert session not in response.text and client.cookies.get(C) not in response.text
    assert session not in client.get("/api/auth/session").text


# --- Rate limits -----------------------------------------------------------------------------

def test_429_carries_retry_after(client):
    for _ in range(security.RULES["login_pair"].limit):
        client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "wrong"})
    response = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "wrong"})
    assert response.status_code == 429
    retry = int(response.headers["Retry-After"])
    assert 0 < retry <= security.RULES["login_pair"].window


def test_forwarded_headers_do_not_reset_the_limit(client):
    for i in range(security.RULES["login_pair"].limit):
        client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "wrong"},
                    headers={"X-Forwarded-For": f"10.0.0.{i}", "X-Real-IP": f"10.0.1.{i}"})
    response = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "wrong"},
                           headers={"X-Forwarded-For": "203.0.113.9"})
    assert response.status_code == 429


def test_attacker_cannot_lock_the_owner_out(client, monkeypatch):
    register(client, "alice@example.com")
    monkeypatch.setattr(security, "client_ip", lambda request: "198.51.100.66")
    codes = [client.post("/api/auth/login", json={"email": "alice@example.com", "password": "guess"}).status_code for _ in range(12)]
    assert codes.count(401) == security.RULES["login_pair"].limit and codes[-1] == 429
    monkeypatch.setattr(security, "client_ip", lambda request: "192.0.2.10")
    assert client.post("/api/auth/login", json={"email": "alice@example.com", "password": PASSWORD}).status_code == 200


def test_successful_logins_do_not_consume_the_failure_budget(client):
    register(client, "alice@example.com")
    for _ in range(security.RULES["login_pair"].limit + 3):
        assert client.post("/api/auth/login", json={"email": "alice@example.com", "password": PASSWORD}).status_code == 200


def test_unknown_email_pays_the_same_hashing_cost(client, monkeypatch):
    calls = []
    real = main.verify_password
    monkeypatch.setattr(main, "verify_password", lambda password, stored: calls.append(stored) or real(password, stored))
    client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "whatever-123"})
    assert calls == [main._DUMMY_HASH]


def test_registration_is_limited_per_ip(client):
    reset_limits(client)
    limit = security.RULES["register_ip"].limit
    codes = [client.post("/api/auth/register", json={"name": "Бот", "email": f"bot{i}@example.com", "password": PASSWORD}).status_code
             for i in range(limit + 1)]
    assert codes[:-1] == [202] * limit and codes[-1] == 429


def test_search_is_limited(client, monkeypatch):
    monkeypatch.setitem(security.RULES, "search", security.Rule(3, 60))
    codes = [client.get("/api/activities", params={"q": "футбол"}).status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]


def test_join_requests_are_limited_per_user(client, monkeypatch):
    host = register(client, "host@example.com")
    guest = register(client, "guest@example.com")
    ids = [create_activity(client, host, title=f"План {i}")["id"] for i in range(3)]
    monkeypatch.setitem(security.RULES, "join_day", security.Rule(2, 86400))
    codes = [client.post(f"/api/activities/{aid}/requests", headers=auth(guest), json={}).status_code for aid in ids]
    assert codes == [201, 201, 429]


def test_rate_limit_rows_hold_no_raw_identifiers(client):
    client.post("/api/auth/login", json={"email": "secret-person@example.com", "password": "wrong"})
    with client.session_factory() as db:
        rows = db.execute(text("SELECT bucket, key_digest FROM rate_limit_hits")).all()
    assert rows and all(len(digest) == 32 for _, digest in rows)
    assert all(b"secret-person" not in digest and b"testclient" not in digest for _, digest in rows)


def test_hits_are_counted_by_one_atomic_upsert(client):
    """The upsert returns the post-increment count, so N hits always yield 1..N with no duplicates."""
    with client.session_factory() as db:
        counts = [security.hit(db, "search", "ip:192.0.2.1")[0] for _ in range(5)]
    assert counts == [1, 2, 3, 4, 5]


def test_forgiving_never_drives_a_counter_negative(client):
    with client.session_factory() as db:
        security.forgive(db, "login_pair", "a@example.com|192.0.2.1")
        security.forgive(db, "login_pair", "a@example.com|192.0.2.1")
        assert security.hit(db, "login_pair", "a@example.com|192.0.2.1")[0] == 1


def test_old_windows_do_not_count(client):
    with client.session_factory() as db:
        for _ in range(3):
            security.hit(db, "search", "ip:192.0.2.1")
        db.execute(text("UPDATE rate_limit_hits SET window_start = :old"), {"old": utc_now() - timedelta(hours=2)})
        db.commit()
        assert security.hit(db, "search", "ip:192.0.2.1")[0] == 1


ENV_PROBE = """
import os
from app import security
print(security.PRODUCTION, security.SESSION_COOKIE, security._cookie_options()["secure"])
"""


@pytest.mark.parametrize("value, production", [
    (None, True), ("", True), ("production", True), ("staging", True), ("Develop", True),
    ("development", False), ("dev", False), (" DEV ", False),
])
def test_production_is_the_default_mode(value, production):
    """Integration risk: only an explicit development value relaxes cookies, docs and secrets."""
    import os
    import subprocess
    import sys

    env = {k: v for k, v in os.environ.items() if k != "LINKUP_ENV"}
    if value is not None:
        env["LINKUP_ENV"] = value
    out = subprocess.run([sys.executable, "-c", ENV_PROBE], env=env, check=True,
                         capture_output=True, text=True).stdout.split()
    assert out == ([str(production), "__Host-linkup_session" if production else "linkup_session", str(production)])


def test_production_refuses_to_invent_a_secret(tmp_path):
    import os
    import subprocess
    import sys

    env = {k: v for k, v in os.environ.items() if k not in {"LINKUP_ENV", "LINKUP_SECRET"}}
    env.update(DATABASE_URL="sqlite://", LINKUP_SECRET_FILE=str(tmp_path / "secret"),
               LINKUP_MAIL_BACKEND="smtp", LINKUP_SMTP_HOST="smtp.example", LINKUP_PUBLIC_URL="https://linkup.example")
    run = subprocess.run([sys.executable, "-c", "import app.main"], env=env, capture_output=True, text=True)
    assert run.returncode != 0 and "LINKUP_SECRET is required" in run.stderr
    assert not (tmp_path / "secret").exists()
    env["LINKUP_ENV"] = "development"
    env["LINKUP_MAIL_BACKEND"] = "memory"
    assert subprocess.run([sys.executable, "-c", "import app.main"], env=env).returncode == 0


def test_distributed_guessing_cannot_lock_the_owners_trusted_device(client, monkeypatch):
    """AUTH-12: exhausting the account-wide bucket from many IPs blocks unknown devices, not the owner."""
    register(client, "owner@example.com")  # registration marks this browser as a trusted device
    assert client.cookies.get(security.DEVICE_COOKIE)
    trusted = client.cookies.get(security.DEVICE_COOKIE)
    client.cookies.delete(security.DEVICE_COOKIE)
    monkeypatch.setitem(security.RULES, "login_email", security.Rule(3, 3600))
    for i in range(3):
        monkeypatch.setattr(security, "client_ip", lambda request, i=i: f"203.0.113.{i + 1}")
        assert client.post("/api/auth/login", json={"email": "owner@example.com", "password": "guess"}).status_code == 401
    monkeypatch.setattr(security, "client_ip", lambda request: "203.0.113.50")
    blocked = client.post("/api/auth/login", json={"email": "owner@example.com", "password": PASSWORD})
    assert blocked.status_code == 429, "a new device still hits the account-wide limit"
    client.cookies.set(security.DEVICE_COOKIE, trusted, domain="testserver.local")
    assert client.post("/api/auth/login", json={"email": "owner@example.com", "password": PASSWORD}).status_code == 200


def test_device_cookie_is_bound_to_one_account(client):
    register(client, "first@example.com")
    token = client.cookies.get(security.DEVICE_COOKIE)
    uid = int(token.split(".")[0])

    class Fake:
        def __init__(self, value):
            self.cookies = {security.DEVICE_COOKIE: value}

    assert security.trusted_device(Fake(token), uid)
    assert not security.trusted_device(Fake(token), uid + 1), "another account's cookie does not bypass its limit"
    forged = f"{uid}.{token.split('.')[1]}.{'0' * 64}"
    assert not security.trusted_device(Fake(forged), uid)
    assert not security.trusted_device(Fake("garbage"), uid)
