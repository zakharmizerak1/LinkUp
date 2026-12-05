"""Реєстрація, вхід, сесії, CSRF і обмеження спроб входу."""

import threading
from concurrent.futures import ThreadPoolExecutor

from .conftest import DEMO_PASSWORD, login, new_client, register, sql


def test_register_creates_session_and_hides_password():
    client = register(email="New.Person@Test.linkup")
    assert client.user["email"] == "new.person@test.linkup"  # email зберігається малими літерами
    assert "password_hash" not in client.user
    me = client.get("/api/me")
    assert me.status_code == 200
    stored = sql("SELECT password_hash FROM users WHERE email = 'new.person@test.linkup'")[0][0]
    assert stored.startswith("$argon2id$")


def test_session_cookie_is_http_only():
    client = new_client()
    response = client.post("/api/auth/login", json={"email": "olena@demo.linkup", "password": DEMO_PASSWORD})
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie


def test_session_token_is_stored_only_as_hash():
    client = login("taras@demo.linkup")
    token = client.cookies.get("linkup_session")
    hashes = [row[0] for row in sql("SELECT token_hash FROM sessions")]
    assert token not in hashes
    assert all(len(value) == 64 for value in hashes)


def test_duplicate_email_is_rejected():
    first = register()
    response = new_client().post("/api/auth/register", json={
        "email": first.email, "password": "another-pass-1", "name": "Двійник", "birth_date": "2001-01-01",
        "district_id": 1})
    assert response.status_code == 409


def test_register_requires_district():
    """FR-01: без району реєстрація не проходить; невідомий район відхиляє зовнішній ключ."""
    data = {"email": "nodistrict@test.linkup", "password": "correct-horse-1", "name": "Без району",
            "birth_date": "2001-01-01"}
    response = new_client().post("/api/auth/register", json=data)
    assert response.status_code == 422
    assert "district_id" in response.json()["fields"]
    response = new_client().post("/api/auth/register", json={**data, "district_id": 999})
    assert response.status_code == 409


def test_register_validates_age_and_password():
    response = new_client().post("/api/auth/register", json={
        "email": "kid@test.linkup", "password": "short", "name": "Д", "birth_date": "2020-01-01"})
    assert response.status_code == 422
    fields = response.json()["fields"]
    assert {"password", "name", "birth_date", "district_id"} <= fields.keys()


def test_guest_session_is_empty_not_error(guest):
    assert guest.get("/api/auth/session").json() == {"user": None, "csrf_token": None}
    assert guest.get("/api/me").status_code == 401


def test_wrong_password_and_rate_limit():
    client = register()
    stranger = new_client()
    for _ in range(5):
        response = stranger.post("/api/auth/login", json={"email": client.email, "password": "wrong-pass-1"})
        assert response.status_code == 401
    # Шоста спроба блокується навіть з правильним паролем.
    response = stranger.post("/api/auth/login", json={"email": client.email, "password": "correct-horse-1"})
    assert response.status_code == 429


def test_parallel_wrong_logins_respect_the_limit():
    """FR-02: десять одночасних спроб з неправильним паролем — не більше 5 перевірок пароля.

    Без advisory-блокування всі потоки встигали б порахувати «0 невдач» і кожен отримав би 401.
    """
    client = register()
    barrier = threading.Barrier(10)

    def attempt(_):
        stranger = new_client()
        barrier.wait()  # усі потоки стартують одночасно
        return stranger.post("/api/auth/login", json={"email": client.email, "password": "wrong-pass-1"}).status_code

    with ThreadPoolExecutor(max_workers=10) as pool:
        codes = list(pool.map(attempt, range(10)))
    assert codes.count(401) == 5
    assert codes.count(429) == 5


def test_unknown_email_gives_same_error():
    response = new_client().post("/api/auth/login", json={"email": "nobody@test.linkup", "password": "whatever-1"})
    assert response.status_code == 401
    assert response.json()["detail"] == "Неправильний email або пароль"


def test_logout_ends_session():
    client = register()
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/me").status_code == 401


def test_password_change_ends_other_sessions():
    first = register()
    second = login(first.email, "correct-horse-1")
    response = first.put("/api/me/password", json={"current_password": "correct-horse-1",
                                                   "new_password": "brand-new-pass-2"})
    assert response.status_code == 204
    assert second.get("/api/me").status_code == 401
    # Перший браузер отримав нову сесію; оновлюємо його CSRF-токен.
    session = first.get("/api/auth/session").json()
    assert session["user"]["id"] == first.user["id"]


def test_wrong_current_password_is_rejected():
    client = register()
    response = client.put("/api/me/password", json={"current_password": "nope-nope-1", "new_password": "brand-new-2"})
    assert response.status_code == 400


def test_missing_csrf_token_is_rejected():
    client = register()
    del client.headers["X-CSRF-Token"]
    response = client.put("/api/me", json={"name": "Без токена", "birth_date": "2000-01-01"})
    assert response.status_code == 403


def test_foreign_origin_is_rejected():
    client = register()
    response = client.put("/api/me", json={"name": "Чужий сайт", "birth_date": "2000-01-01"},
                          headers={"Origin": "https://evil.example"})
    assert response.status_code == 403


def test_blocked_user_cannot_log_in():
    client = register()
    sql("UPDATE users SET is_blocked = true WHERE id = %s", client.user["id"])
    assert client.get("/api/me").status_code == 401
    response = new_client().post("/api/auth/login", json={"email": client.email, "password": "correct-horse-1"})
    assert response.status_code == 403


def test_security_headers_and_spa_routes():
    client = new_client()
    page = client.get("/activities/1")  # адреса застосунку віддає index.html
    assert page.status_code == 200
    assert "text/html" in page.headers["content-type"]
    csp = page.headers["content-security-policy"]
    assert "script-src 'self'" in csp and "style-src 'self'" in csp and "unsafe-inline" not in csp
    assert "frame-ancestors 'none'" in csp
    assert page.headers["x-content-type-options"] == "nosniff"
    assert client.get("/api/unknown").status_code == 404  # невідомий API не підміняється сторінкою
