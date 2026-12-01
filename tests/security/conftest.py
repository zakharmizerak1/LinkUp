"""Isolated fixtures for LinkUp security tests.

Every test gets a fresh in-memory SQLite database and a cleared in-process rate limiter.
Environment defaults are set before importing the app so that importing `app.main`
never touches a real `linkup.db` or writes `.linkup_secret` in the working directory.
"""
import os

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("LINKUP_SECRET", "security-tests-only-secret-0123456789abcdef")

from datetime import datetime, timedelta, timezone  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

import app.main as main  # noqa: E402
from app import security  # noqa: E402
from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Category, Interest  # noqa: E402
from tests.browser import ORIGIN, browser_like, session_token  # noqa: E402,F401

PASSWORD = "password123"


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


@pytest.fixture
def client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(engine)

    def override_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    with session_factory() as db:
        db.add_all([Category(name="Спорт"), Category(name="Кіно"), Interest(name="Футбол")])
        db.commit()
    with TestClient(app) as test_client:
        test_client.session_factory = session_factory
        browser_like(test_client)
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()


def reset_limits(client):
    with client.session_factory() as db:
        security.reset_rate_limits(db)


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def register(client, email, name="Тестовий користувач"):
    reset_limits(client)  # registration limit is per IP; tests must not trip it by accident
    response = client.post("/api/auth/register", json={"name": name, "email": email, "password": PASSWORD, "city": "Львів"})
    assert response.status_code == 201, response.text
    return session_token(client, response)


def login(client, email, password=PASSWORD):
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return session_token(client, response)


def activity_payload(**overrides):
    data = {
        "title": "Футбол у парку",
        "description": "Граємо разом",
        "category_id": 1,
        "city": "Львів",
        "location": "Стрийський парк",
        "starts_at": (utc_now() + timedelta(days=3)).isoformat(),
        "max_participants": 4,
    }
    data.update(overrides)
    return data


def create_activity(client, token, **overrides):
    response = client.post("/api/activities", headers=auth(token), json=activity_payload(**overrides))
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
def world(client):
    """Host with one activity, an accepted participant, a pending applicant and an outsider."""
    host = register(client, "host@example.com", "Організатор")
    member = register(client, "member@example.com", "Учасник")
    pending = register(client, "pending@example.com", "Заявник")
    outsider = register(client, "outsider@example.com", "Сторонній")
    activity = create_activity(client, host)
    member_request = client.post(f"/api/activities/{activity['id']}/requests", headers=auth(member), json={"message": "Буду"}).json()
    pending_request = client.post(f"/api/activities/{activity['id']}/requests", headers=auth(pending), json={"message": "Можна?"}).json()
    assert client.patch(f"/api/requests/{member_request['id']}", headers=auth(host), json={"status": "accepted"}).status_code == 200
    conversation_id = next(c["conversation_id"] for c in client.get("/api/chats", headers=auth(host)).json() if c["activity"]["id"] == activity["id"])
    return {
        "host": host,
        "member": member,
        "pending": pending,
        "outsider": outsider,
        "activity": activity,
        "pending_request_id": pending_request["id"],
        "conversation_id": conversation_id,
    }


@pytest.fixture(autouse=True)
def steady_rate_window(monkeypatch):
    """Pin the limiter's window to the test's start time.

    Windows are aligned to the epoch, so a burst of slow PBKDF2 logins could straddle a 15-minute
    boundary and silently restart the count, making limit assertions flaky. Real elapsed time is
    irrelevant to these tests; tests that need an old window rewrite `window_start` in the DB.
    """
    from app import security

    frozen = security.utc_now()
    original = security._window_start
    monkeypatch.setattr(security, "_window_start", lambda rule, now: original(rule, frozen))
