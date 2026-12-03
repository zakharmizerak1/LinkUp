"""FR-004, FR-006, Q02, SEC-007, SEC-008: підтвердження email, відновлення пароля й Argon2id."""
import base64
import hashlib
import os
import subprocess
import sys
from datetime import timedelta

from sqlalchemy import select, text, update

from app import mailer, passwords, security
from app.models import User, account_tokens

from .conftest import PASSWORD, auth, login, mail_token, register, reset_limits, utc_now

NEW_PASSWORD = "another-password-42"


def signup(client, email, name="Нова людина", password=PASSWORD):
    reset_limits(client)
    return client.post("/api/auth/register", json={"name": name, "email": email, "password": password})


def mails(email, kind=None):
    return [m for m in mailer.OUTBOX if m.to == email and (kind is None or m.kind == kind)]


# --- Підтвердження email -------------------------------------------------------------------------

def test_unverified_account_cannot_sign_in_until_the_link_is_used(client):
    assert signup(client, "new@example.com").status_code == 202
    wrong = client.post("/api/auth/login", json={"email": "new@example.com", "password": "wrong-password"})
    assert wrong.status_code == 401, "the unverified state is revealed only with the right password"
    blocked = client.post("/api/auth/login", json={"email": "new@example.com", "password": PASSWORD})
    assert blocked.status_code == 403 and blocked.json()["code"] == "email_unverified"
    assert security.SESSION_COOKIE not in blocked.cookies
    token = mail_token("new@example.com")
    assert client.post("/api/auth/verify-email", json={"token": token}).status_code == 200
    again = client.post("/api/auth/verify-email", json={"token": token})
    assert again.status_code == 400 and again.json()["code"] == "invalid_token", "links are single-use"
    assert client.post("/api/auth/login", json={"email": "new@example.com", "password": PASSWORD}).status_code == 200


def test_tokens_are_stored_hashed_expire_and_keep_their_kind(client):
    signup(client, "new@example.com")
    token = mail_token("new@example.com")
    with client.session_factory() as db:
        row = db.execute(select(account_tokens)).mappings().one()
        assert row["kind"] == "verify" and row["token_digest"] == hashlib.sha256(token.encode()).digest()
        db.execute(update(account_tokens).values(expires_at=utc_now() - timedelta(seconds=1),
                                                 issued_at=utc_now() - timedelta(hours=25)))
        db.commit()
    assert client.post("/api/auth/verify-email", json={"token": token}).status_code == 400, "expired"
    reset_limits(client)
    assert client.post("/api/auth/verification", json={"email": "new@example.com"}).status_code == 202
    fresh = mail_token("new@example.com")
    assert fresh != token
    reset = client.post("/api/auth/password-reset/confirm", json={"token": fresh, "new_password": NEW_PASSWORD})
    assert reset.status_code == 400, "a verification link is not a password-reset link"


def test_a_new_link_invalidates_the_previous_one(client):
    signup(client, "new@example.com")
    first = mail_token("new@example.com")
    client.post("/api/auth/verification", json={"email": "new@example.com"})
    second = mail_token("new@example.com")
    assert client.post("/api/auth/verify-email", json={"token": first}).status_code == 400
    assert client.post("/api/auth/verify-email", json={"token": second}).status_code == 200


def test_links_carry_the_token_in_the_fragment_and_use_the_configured_origin(client, monkeypatch):
    monkeypatch.setattr(mailer, "PUBLIC_URL", "https://linkup.example")
    signup(client, "new@example.com", name="<b>Аліса</b>")
    mail = mails("new@example.com", "verify")[-1]
    assert "https://linkup.example/verify-email#token=" in mail.text
    assert "?token=" not in mail.text and "testserver" not in mail.text
    assert "<b>Аліса</b>" not in mail.html and "&lt;b&gt;Аліса&lt;/b&gt;" in mail.html


# --- Нейтральні відповіді та повторна реєстрація -------------------------------------------------

def test_repeat_registration_never_changes_the_existing_password(client):
    register(client, "alice@example.com")
    response = signup(client, "alice@example.com", name="Зловмисник", password="attacker-password")
    assert response.status_code == 202
    assert client.post("/api/auth/login", json={"email": "alice@example.com", "password": "attacker-password"}).status_code == 401
    assert login(client, "alice@example.com")
    exists = mails("alice@example.com", "exists")
    assert len(exists) == 1 and "/reset-password#token=" in exists[0].text


def test_squatted_unverified_address_is_reclaimed_by_the_mailbox_owner(client):
    signup(client, "victim@example.com", name="Зловмисник", password="attacker-password")
    signup(client, "victim@example.com", name="Власник", password="owner-password-1")
    token = mail_token("victim@example.com", "exists")
    done = client.post("/api/auth/password-reset/confirm", json={"token": token, "new_password": "owner-password-2"})
    assert done.status_code == 200
    assert client.post("/api/auth/login", json={"email": "victim@example.com", "password": "attacker-password"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "victim@example.com", "password": "owner-password-2"}).status_code == 200


def test_reset_request_is_neutral_and_mails_only_real_accounts(client):
    register(client, "alice@example.com")
    known = client.post("/api/auth/password-reset", json={"email": "Alice@Example.com "})
    unknown = client.post("/api/auth/password-reset", json={"email": "ghost@example.com"})
    assert known.status_code == unknown.status_code == 202 and known.json() == unknown.json()
    assert len(mails("alice@example.com", "reset")) == 1 and not mails("ghost@example.com")


# --- Відновлення пароля --------------------------------------------------------------------------

def test_password_reset_revokes_sessions_and_links_atomically(client):
    old_session = register(client, "alice@example.com")
    client.post("/api/auth/password-reset", json={"email": "alice@example.com"})
    token = mail_token("alice@example.com", "reset")
    done = client.post("/api/auth/password-reset/confirm", json={"token": token, "new_password": NEW_PASSWORD})
    assert done.status_code == 200 and security.SESSION_COOKIE not in done.cookies
    assert client.get("/api/me", headers=auth(old_session)).status_code == 401, "every session is revoked"
    assert client.post("/api/auth/password-reset/confirm", json={"token": token, "new_password": "third-password-1"}).status_code == 400
    assert client.post("/api/auth/login", json={"email": "alice@example.com", "password": PASSWORD}).status_code == 401
    assert login(client, "alice@example.com", NEW_PASSWORD)
    assert mails("alice@example.com", "changed"), "the owner is told the password changed"
    with client.session_factory() as db:
        assert db.scalar(text("SELECT count(*) FROM account_tokens WHERE consumed_at IS NULL")) == 0


def test_reset_password_policy_and_suspended_accounts(client):
    register(client, "alice@example.com")
    client.post("/api/auth/password-reset", json={"email": "alice@example.com"})
    token = mail_token("alice@example.com", "reset")
    short = client.post("/api/auth/password-reset/confirm", json={"token": token, "new_password": "short"})
    assert short.status_code == 422 and "short" not in short.text
    with client.session_factory() as db:
        db.execute(update(User).values(status="suspended"))
        db.commit()
    mailer.OUTBOX.clear()
    assert client.post("/api/auth/password-reset", json={"email": "alice@example.com"}).status_code == 202
    assert not mails("alice@example.com"), "suspended accounts get no recovery mail"


def test_mailbox_flooding_is_silently_capped_and_ip_limit_is_visible(client):
    register(client, "alice@example.com")
    mailer.OUTBOX.clear()
    reset_limits(client)
    codes = [client.post("/api/auth/password-reset", json={"email": "alice@example.com"}).status_code for _ in range(5)]
    assert codes == [202] * 5
    assert len(mails("alice@example.com")) == security.RULES["mail_email"].limit
    codes = [client.post("/api/auth/password-reset", json={"email": f"x{i}@example.com"}).status_code for i in range(10)]
    assert codes[-1] == 429, "the per-IP limit stops enumeration and spam alike"


def test_change_password_mails_the_owner_and_kills_open_reset_links(client):
    token = register(client, "alice@example.com")
    client.post("/api/auth/password-reset", json={"email": "alice@example.com"})
    link = mail_token("alice@example.com", "reset")
    changed = client.post("/api/me/password", headers=auth(token), json={"current_password": PASSWORD, "new_password": NEW_PASSWORD})
    assert changed.status_code == 200
    assert mails("alice@example.com", "changed")
    assert client.post("/api/auth/password-reset/confirm", json={"token": link, "new_password": "third-password-1"}).status_code == 400


# --- Argon2id і перехешування (SEC-008) -----------------------------------------------------------

def legacy_pbkdf2(password, iterations=310_000):
    salt = os.urandom(16)
    key = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations)
    return f"pbkdf2_sha256${iterations}$" + base64.urlsafe_b64encode(salt + key).decode()


def test_legacy_pbkdf2_hash_is_upgraded_after_successful_login(client):
    register(client, "alice@example.com")
    legacy = legacy_pbkdf2(PASSWORD)
    with client.session_factory() as db:
        db.execute(update(User).values(password_hash=legacy))
        db.commit()
    reset_limits(client)
    assert client.post("/api/auth/login", json={"email": "alice@example.com", "password": "wrong"}).status_code == 401
    with client.session_factory() as db:
        assert db.scalar(select(User.password_hash)) == legacy, "a failed login never rewrites the hash"
    assert login(client, "alice@example.com")
    with client.session_factory() as db:
        upgraded = db.scalar(select(User.password_hash))
    assert upgraded.startswith("$argon2id$") and not passwords.needs_rehash(upgraded)
    assert login(client, "alice@example.com"), "the new hash still accepts the same password"


def test_oldest_unprefixed_hashes_still_verify():
    salt = os.urandom(16)
    stored = base64.urlsafe_b64encode(salt + hashlib.pbkdf2_hmac("sha256", b"pw-123456789", salt, 180_000)).decode()
    assert passwords.verify_password("pw-123456789", stored) and passwords.needs_rehash(stored)
    assert not passwords.verify_password("wrong", stored)
    assert not passwords.verify_password("anything", "garbage$value")


def test_production_refuses_mail_backends_that_log_tokens():
    env = {**os.environ, "LINKUP_ENV": "production", "LINKUP_MAIL_BACKEND": "console"}
    result = subprocess.run([sys.executable, "-c", "import app.mailer"], env=env, capture_output=True, text=True)
    assert result.returncode != 0 and "LINKUP_MAIL_BACKEND=smtp" in result.stderr
    env.update(LINKUP_MAIL_BACKEND="smtp", LINKUP_SMTP_HOST="smtp.example", LINKUP_PUBLIC_URL="")
    result = subprocess.run([sys.executable, "-c", "import app.mailer"], env=env, capture_output=True, text=True)
    assert result.returncode != 0 and "LINKUP_PUBLIC_URL" in result.stderr
