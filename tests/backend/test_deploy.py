"""Налаштування публічної демонстраційної версії: проксі, походження запиту, ліміти, код запрошення."""

from starlette.requests import Request

from backend import config
from backend.security import client_ip

from .conftest import new_client, register

NEW_USER = {"name": "Гість демо", "password": "correct-horse-1", "birth_date": "2000-01-01", "district_id": 1}


def fake_request(forwarded: str) -> Request:
    return Request({"type": "http", "headers": [(b"x-forwarded-for", forwarded.encode())], "client": ("10.0.0.1", 5000)})


def test_client_ip_ignores_forwarded_header_without_proxy(monkeypatch):
    monkeypatch.setattr(config, "TRUST_PROXY", False)
    assert client_ip(fake_request("1.2.3.4")) == "10.0.0.1"


def test_client_ip_takes_address_added_by_proxy(monkeypatch):
    # Ліву адресу міг написати сам клієнт; останню дописує проксі хостингу.
    monkeypatch.setattr(config, "TRUST_PROXY", True)
    assert client_ip(fake_request("6.6.6.6, 203.0.113.7")) == "203.0.113.7"


def test_client_ip_ignores_real_ip_header_set_by_client(monkeypatch):
    # X-Real-IP проксі не гарантує, тому підроблене значення не змінює ключ ліміту.
    monkeypatch.setattr(config, "TRUST_PROXY", True)
    request = Request({"type": "http", "client": ("10.0.0.1", 5000),
                       "headers": [(b"x-real-ip", b"6.6.6.6"), (b"x-forwarded-for", b"6.6.6.6, 203.0.113.9")]})
    assert client_ip(request) == "203.0.113.9"


def test_public_origin_is_required_for_changes(monkeypatch):
    monkeypatch.setattr(config, "PUBLIC_ORIGIN", "https://linkup.example")
    login = {"email": "nobody@test.linkup", "password": "whatever-123"}
    assert new_client().post("/api/auth/login", json=login).status_code == 403  # Origin http://testserver
    client = new_client()
    client.headers["Origin"] = "https://linkup.example"
    assert client.post("/api/auth/login", json=login).status_code == 401


def test_email_limit_holds_when_ip_changes(monkeypatch):
    # Зловмисник змінює IP (або підробляє заголовок) — лічильник для самого email однаково спрацює.
    monkeypatch.setattr(config, "TRUST_PROXY", True)
    monkeypatch.setattr(config, "LOGIN_MAX_FAILURES_PER_EMAIL", 3)
    client = new_client()
    codes = [
        client.post("/api/auth/login", json={"email": "olena@demo.linkup", "password": "wrong-pass-1"},
                    headers={"X-Forwarded-For": f"198.51.100.{n}"}).status_code
        for n in range(5)
    ]
    assert codes == [401, 401, 401, 429, 429]


def test_large_body_is_rejected():
    response = new_client().post("/api/auth/login", content=b"x" * (config.MAX_BODY_BYTES + 1),
                                 headers={"Content-Type": "application/json"})
    assert response.status_code == 413


def test_write_requests_are_rate_limited(monkeypatch):
    monkeypatch.setattr(config, "WRITE_REQUESTS_PER_MINUTE", 3)
    client = new_client()
    codes = [client.post("/api/auth/login", json={"email": "x@test.linkup", "password": "p"}).status_code for _ in range(4)]
    assert codes[-1] == 429 and 429 not in codes[:3]


def test_registrations_are_rate_limited(monkeypatch):
    monkeypatch.setattr(config, "REGISTRATIONS_PER_HOUR", 2)
    client = new_client()
    codes = [client.post("/api/auth/register", json={**NEW_USER, "email": f"limit{n}@test.linkup"}).status_code
             for n in range(3)]
    assert codes == [201, 201, 429]


def test_total_registration_limit_holds_with_spoofed_ips(monkeypatch):
    # Навіть якщо IP вдалося змінити (інший пристрій, VPN), загальна межа реєстрацій спрацює.
    monkeypatch.setattr(config, "TRUST_PROXY", True)
    monkeypatch.setattr(config, "REGISTRATIONS_PER_HOUR_TOTAL", 2)
    client = new_client()
    codes = [client.post("/api/auth/register", json={**NEW_USER, "email": f"spoof{n}@test.linkup"},
                         headers={"X-Forwarded-For": f"192.0.2.{n}"}).status_code for n in range(3)]
    assert codes == [201, 201, 429]


def test_invite_code_controls_registration(monkeypatch):
    monkeypatch.setattr(config, "INVITE_CODE", "lviv-demo-code")
    client = new_client()
    assert client.get("/api/auth/registration").json() == {"invite_required": True}
    data = {**NEW_USER, "email": "invite@test.linkup"}
    assert client.post("/api/auth/register", json=data).status_code == 403
    assert client.post("/api/auth/register", json={**data, "invite_code": "wrong"}).status_code == 403
    assert client.post("/api/auth/register", json={**data, "invite_code": "lviv-demo-code"}).status_code == 201


def test_registration_is_open_without_invite_code():
    assert new_client().get("/api/auth/registration").json() == {"invite_required": False}
    register()


def test_static_files_are_revalidated():
    assert new_client().get("/static/app.js").headers["cache-control"] == "no-cache"


def test_internal_error_details_are_hidden(monkeypatch):
    from fastapi.testclient import TestClient

    from backend.main import app
    from backend.routers import catalog

    def broken(*args, **kwargs):
        raise RuntimeError("secret connection string postgresql://owner:pw@db")

    monkeypatch.setattr(catalog, "select", broken)
    response = TestClient(app, raise_server_exceptions=False).get("/api/categories")
    assert response.status_code == 500
    assert response.json() == {"detail": "Сталася помилка на сервері. Спробуй ще раз."}
    assert "secret" not in response.text


def test_hosting_refuses_unsafe_settings(monkeypatch):
    # На Render (RENDER=true) застосунок не стартує з локальними налаштуваннями.
    import pytest

    monkeypatch.setenv("RENDER", "true")
    with pytest.raises(RuntimeError, match="LINKUP_INVITE_CODE"):
        config.check_public_config()
    monkeypatch.setattr(config, "PUBLIC_ORIGIN", "https://linkup.example")
    monkeypatch.setattr(config, "ALLOWED_HOSTS", ["linkup.example"])
    monkeypatch.setattr(config, "COOKIE_SECURE", True)
    monkeypatch.setattr(config, "INVITE_CODE", "code")
    monkeypatch.setattr(config, "API_DOCS", False)
    config.check_public_config()


def test_database_url_from_hosting_gets_psycopg_driver():
    from backend.db import with_psycopg_driver

    assert with_psycopg_driver("postgresql://u:p@dpg-x-a/linkup") == "postgresql+psycopg://u:p@dpg-x-a/linkup"
    assert with_psycopg_driver("postgres://u:p@h/db") == "postgresql+psycopg://u:p@h/db"
    assert with_psycopg_driver("postgresql+psycopg://u:p@h/db") == "postgresql+psycopg://u:p@h/db"
