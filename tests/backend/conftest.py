"""Спільні налаштування тестів.

Тести працюють з окремою базою linkup_test у тому самому контейнері PostgreSQL.
Перед запуском тестів базу створюють заново з db/schema.sql, db/views.sql, db/seed.sql
і db/grants.sql, тож навчальна база linkup_study не змінюється.

Застосунок у тестах працює під роллю linkup_app з правами з db/grants.sql — так само,
як на сайті. Тому тест упаде, якщо якоїсь потрібної привілеї не вистачає.

Потрібна змінна середовища з адресою сервера PostgreSQL і паролем власника, напр.:
    LINKUP_TEST_SERVER=postgresql://linkup_owner:ПАРОЛЬ@127.0.0.1:5433
"""

import itertools
import os
from pathlib import Path

import psycopg
import pytest

SERVER = os.environ.get("LINKUP_TEST_SERVER")
if not SERVER:
    pytest.exit("Задай LINKUP_TEST_SERVER (див. tests/backend/conftest.py)", returncode=2)

ROOT = Path(__file__).resolve().parents[2]  # корінь репозиторію
TEST_DB_URL = f"{SERVER}/linkup_test"


def create_test_database() -> None:
    with psycopg.connect(f"{SERVER}/postgres", autocommit=True) as conn:
        conn.execute("DROP DATABASE IF EXISTS linkup_test WITH (FORCE)")
        conn.execute("CREATE DATABASE linkup_test")
        # Роль спільна для всього сервера. Якщо її ще немає (чистий сервер), створюємо без входу за паролем.
        if conn.execute("SELECT 1 FROM pg_roles WHERE rolname = 'linkup_app'").fetchone() is None:
            conn.execute("CREATE ROLE linkup_app NOLOGIN")
    with psycopg.connect(TEST_DB_URL, autocommit=True) as conn:
        for name in ("schema.sql", "views.sql", "seed.sql", "grants.sql"):
            conn.execute((ROOT / "db" / name).read_text(encoding="utf-8"))


create_test_database()
# Застосунок підключається до тестової бази як власник, але одразу перемикається на роль linkup_app
# (параметр role). Змінні задаємо до імпорту backend.
APP_DB_URL = TEST_DB_URL.replace("postgresql://", "postgresql+psycopg://") + "?options=-c%20role%3Dlinkup_app"
os.environ["DATABASE_URL"] = APP_DB_URL
os.environ["LINKUP_MEDIA_DIR"] = str(ROOT / ".pytest_cache" / "media")
# Тести роблять сотні запитів з одного «IP»; власні ліміти частоти перевіряє test_deploy.py.
os.environ["LINKUP_WRITE_LIMIT"] = "100000"
os.environ["LINKUP_REGISTER_LIMIT"] = "100000"
os.environ["LINKUP_REGISTER_LIMIT_TOTAL"] = "100000"

from fastapi.testclient import TestClient  # noqa: E402

from backend.main import app, recent_requests  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_rate_limits():
    recent_requests.clear()

counter = itertools.count(1)
DEMO_PASSWORD = "demo-pass-2026"


def new_client() -> TestClient:
    # Origin потрібен для захисту від CSRF: запити, що змінюють дані, приймаються лише з нашого сайту.
    return TestClient(app, headers={"Origin": "http://testserver"})


def register(**fields) -> TestClient:
    """Реєструє нового користувача і повертає клієнт, що вже увійшов (з cookie та CSRF-токеном)."""
    number = next(counter)
    data = {
        "email": f"user{number}@test.linkup",
        "password": "correct-horse-1",
        "name": f"Тестер {number}",
        "birth_date": "2000-05-05",
        "district_id": 1,
    }
    data.update(fields)
    client = new_client()
    response = client.post("/api/auth/register", json=data)
    assert response.status_code == 201, response.text
    body = response.json()
    client.headers["X-CSRF-Token"] = body["csrf_token"]
    client.user = body["user"]
    client.email = data["email"]
    return client


def login(email: str, password: str = DEMO_PASSWORD) -> TestClient:
    client = new_client()
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    client.headers["X-CSRF-Token"] = response.json()["csrf_token"]
    client.user = response.json()["user"]
    return client


def sql(query: str, *params):
    """Виконує SQL напряму в тестовій базі (для перевірки вмісту таблиць)."""
    with psycopg.connect(TEST_DB_URL, autocommit=True) as conn:
        cursor = conn.execute(query, params)
        return cursor.fetchall() if cursor.description else None


def make_admin(client: TestClient) -> TestClient:
    sql("UPDATE users SET role = 'admin' WHERE id = %s", client.user["id"])
    return client


def future_activity(**fields) -> dict:
    data = {
        "title": "Тестова прогулянка",
        "description": "Опис",
        "category_id": 4,
        "district_id": 1,
        "location": "Площа Ринок, 1",
        "latitude": 49.8418,
        "longitude": 24.0317,
        "starts_at": "2030-06-01T18:00:00+03:00",
        "max_participants": 3,
    }
    data.update(fields)
    return data


@pytest.fixture
def host():
    return register()


@pytest.fixture
def guest():
    return new_client()
