import pytest
from alembic import command
from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.database import Base, get_db
from app.main import app
import app.main as main
from app.models import Category, Interest

def utc_now(): return datetime.now(timezone.utc).replace(tzinfo=None)

@pytest.fixture(params=["sqlite", "postgresql"])
def client(request, monkeypatch):
    if request.param == "sqlite":
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(engine)
    else:
        engine = request.getfixturevalue("postgres_engine")
        command.upgrade(request.getfixturevalue("alembic_config"), "head")
    TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr(main, "prepare_sqlite", lambda: None)
    monkeypatch.setattr(main, "_attempts", {})
    def override_db():
        db=TestingSession()
        try: yield db
        finally: db.close()
    app.dependency_overrides[get_db]=override_db
    with TestingSession() as db:
        db.add_all([Category(name="Спорт"),Category(name="Кіно"),Interest(name="Футбол")]);db.commit()
    with TestClient(app) as c:
        c.testing_session=TestingSession
        yield c
    app.dependency_overrides.clear()
    if request.param == "sqlite":
        engine.dispose()

def register(client,email,name):
    response=client.post("/api/auth/register",json={"name":name,"email":email,"password":"password123","city":"Львів"})
    assert response.status_code==201
    return response.json()["token"]

def auth(token): return {"Authorization":f"Bearer {token}"}

def test_registration_login_and_profile(client):
    assert client.get("/").status_code==200
    assert client.get("/api/health").json()=={"status":"ok"}
    for path in ["/explore","/how","/profile","/my-activities","/chats","/welcome","/admin"]:
        assert client.get(path).status_code==200
    assert client.get("/static/enhancements.css").status_code==200
    assert "welcome-shell" in client.get("/static/enhancements.css").text
    assert "renderChatPage" in client.get("/static/app.js").text
    assert client.get("/").headers["x-content-type-options"]=="nosniff"
    token=register(client,"one@example.com","Андрій")
    assert client.get("/api/me",headers=auth(token)).json()["name"]=="Андрій"
    interest=client.get("/api/interests").json()[0]["id"]
    profile=client.put("/api/me",headers=auth(token),json={"name":"Андрій","city":"Київ","bio":"Граю у футбол","interest_ids":[interest]}).json()
    assert profile["city"]=="Київ" and profile["interests"][0]["name"]=="Футбол"
    assert profile["role"]=="user"
    assert client.post("/api/auth/login",json={"email":"ONE@example.com","password":"password123"}).status_code==200
    assert client.post("/api/auth/register",json={"name":"Other","email":"one@example.com","password":"password123"}).status_code==409

def test_admin_access_and_logout_revokes_token(client):
    response=client.post("/api/auth/register",json={"name":"Адмін","email":"admin@example.com","password":"password123","city":"Львів","role":"admin"})
    assert response.status_code==201 and response.json()["user"]["role"]=="user"
    token=response.json()["token"]
    assert client.get("/api/admin/overview",headers=auth(token)).status_code==403
    with client.testing_session() as db:
        from app.models import User
        admin=db.scalar(select(User).where(User.email=="admin@example.com"));admin.role="admin";db.commit()
    admin_token=client.post("/api/auth/login",json={"email":"admin@example.com","password":"password123"}).json()["token"]
    assert client.get("/api/admin/overview",headers=auth(admin_token)).status_code==200
    assert client.get("/api/admin/users",headers=auth(admin_token)).json()[0]["role"]=="admin"
    category=client.get("/api/categories").json()[0]["id"]
    activity=client.post("/api/activities",headers=auth(admin_token),json={"title":"Тестова зустріч","description":"","category_id":category,"city":"Львів","location":"Центр","starts_at":(utc_now()+timedelta(days=2)).isoformat(),"max_participants":3}).json()
    cancel = f"/api/admin/activities/{activity['id']}"
    assert client.delete(cancel, headers=auth(admin_token)).status_code == 422
    assert client.request("DELETE", cancel, headers=auth(admin_token), json={"reason": "   "}).status_code == 422
    ordinary_token = register(client, "audit-reader@example.test", "Звичайний користувач")
    assert client.get("/api/admin/actions", headers=auth(ordinary_token)).status_code == 403
    assert client.get("/api/admin/actions", headers=auth(admin_token)).json()["items"] == []
    assert client.request("DELETE", cancel, headers=auth(admin_token),
                          json={"reason": "  Зміна графіка  "}).status_code == 204
    actions = client.get("/api/admin/actions?limit=1", headers=auth(admin_token)).json()
    assert actions["next_offset"] is None
    assert len(actions["items"]) == 1
    item = actions["items"][0]
    assert item["reason"] == "Зміна графіка"
    assert item["target_activity_id"] == activity["id"] and item["actor_id"] == admin.id
    assert item["action"] == "cancel_activity" and item["created_at"].endswith("Z")
    assert client.post("/api/auth/logout",headers=auth(admin_token)).status_code==200
    assert client.get("/api/me",headers=auth(admin_token)).status_code==401

def test_auth_attempt_limit_and_password_minimum(client):
    main._attempts.clear()
    assert client.post("/api/auth/register",json={"name":"Короткий","email":"short@example.com","password":"tiny"}).status_code==422
    for _ in range(8):
        assert client.post("/api/auth/login",json={"email":"nobody@example.com","password":"wrong"}).status_code==401
    assert client.post("/api/auth/login",json={"email":"nobody@example.com","password":"wrong"}).status_code==429
    main._attempts.clear()

def test_search_create_join_and_accept(client):
    host=register(client,"host@example.com","Автор")
    guest=register(client,"guest@example.com","Гість")
    categories=client.get("/api/categories").json(); category=next(x for x in categories if x["name"]=="Спорт")["id"]
    data={"title":"Футбол у парку","description":"Граємо разом","category_id":category,"city":"Львів","location":"Стрийський парк","starts_at":(utc_now()+timedelta(days=4)).isoformat(),"max_participants":3}
    created=client.post("/api/activities",headers=auth(host),json=data)
    assert created.status_code==201,created.text
    activity=created.json(); aid=activity["id"]
    assert len(client.get("/api/activities",params={"city":"Львів","category_id":category}).json())==1
    assert len(client.get("/api/activities",params={"city":"Київ"}).json())==0
    request=client.post(f"/api/activities/{aid}/requests",headers=auth(guest),json={"message":"Можу бути вчасно"})
    assert request.status_code==201
    assert client.post(f"/api/activities/{aid}/requests",headers=auth(guest),json={}).status_code==409
    chat=client.get("/api/chats",headers=auth(host)).json()[0]
    assert client.get("/api/chats",headers=auth(guest)).json()==[]
    assert client.get(f"/api/chats/{chat['conversation_id']}/messages",headers=auth(guest)).status_code==404
    assert client.post(f"/api/chats/{chat['conversation_id']}/messages",headers=auth(guest),json={"body":"Поки заявка очікує"}).status_code==404
    assert client.get(f"/api/activities/{aid}",headers=auth(host)).json()["requests"][0]["status"]=="pending"
    assert client.patch(f"/api/requests/{request.json()['id']}",headers=auth(host),json={"status":"accepted"}).json()["status"]=="accepted"
    detail=client.get(f"/api/activities/{aid}",headers=auth(guest)).json()
    assert [p["name"] for p in detail["participants"]]==["Автор","Гість"]
    assert detail["my_request_status"]=="accepted"
    assert client.get("/api/my/activities",headers=auth(host)).json()[0]["requests"][0]["status"]=="accepted"
    assert client.get("/api/my/requests",headers=auth(guest)).json()[0]["status"]=="accepted"
    sent=client.post(f"/api/chats/{chat['conversation_id']}/messages",headers=auth(guest),json={"body":"Привіт! До зустрічі."})
    assert sent.status_code==201
    assert client.get(f"/api/chats/{chat['conversation_id']}/messages",headers=auth(host)).json()[0]["body"]=="Привіт! До зустрічі."
    outsider=register(client,"stranger@example.com","Сторонній")
    assert client.get(f"/api/chats/{chat['conversation_id']}/messages",headers=auth(outsider)).status_code==404

def test_activity_owner_permissions_and_delete(client):
    host=register(client,"owner@example.com","Власник"); other=register(client,"other@example.com","Інший")
    category=client.get("/api/categories").json()[0]["id"]
    data={"title":"Кіно разом","description":"","category_id":category,"city":"Київ","location":"Центр","starts_at":(utc_now()+timedelta(days=2)).isoformat(),"max_participants":4}
    activity=client.post("/api/activities",headers=auth(host),json=data).json()
    assert client.put(f"/api/activities/{activity['id']}",headers=auth(other),json=data).status_code==403
    assert client.delete(f"/api/activities/{activity['id']}",headers=auth(other)).status_code==403
    data["title"]="Кіно у вихідні"
    assert client.put(f"/api/activities/{activity['id']}",headers=auth(host),json=data).json()["title"]=="Кіно у вихідні"
    assert client.delete(f"/api/activities/{activity['id']}",headers=auth(host)).status_code==204
    assert client.get(f"/api/activities/{activity['id']}").status_code==404


def test_activity_history_and_timezone(client):
    host = register(client, "historian@example.test", "Організатор")
    guest = register(client, "participant@example.test", "Учасник")
    category_id = client.get("/api/categories").json()[0]["id"]
    starts = (datetime.now(timezone.utc) + timedelta(days=2)).astimezone(timezone(timedelta(hours=3)))
    values = {"title": "Запланована зустріч", "city": "Львів", "category_id": category_id,
              "starts_at": starts.isoformat(), "max_participants": 2, "budget": 15,
              "latitude": 49.84, "longitude": 24.03}
    response = client.post("/api/activities", headers=auth(host), json=values)
    assert response.status_code == 201
    activity = response.json()
    assert datetime.fromisoformat(activity["starts_at"]) == starts.astimezone(timezone.utc)
    url = f"/api/activities/{activity['id']}"
    filtered = client.get("/api/activities", params={"category_ids": category_id, "max_budget": 15})
    assert filtered.json()[0]["id"] == activity["id"]
    assert client.get("/api/activities", params={"max_budget": 14}).json() == []
    assert client.post(url + "/complete", headers=auth(host)).status_code == 409

    request = client.post(url + "/requests", headers=auth(guest), json={}).json()
    assert client.patch(f"/api/requests/{request['id']}", headers=auth(host),
                        json={"status": "accepted"}).status_code == 200
    guest_id = client.get("/api/me", headers=auth(guest)).json()["id"]
    assert client.delete(f"{url}/participants/{guest_id}", headers=auth(guest)).status_code == 204
    history = client.get("/api/my/requests", headers=auth(guest)).json()
    assert history[0]["status"] == "left" and history[0]["activity"]["spots_left"] == 1
    assert client.delete(url, headers=auth(host)).status_code == 204
    assert client.get(url).status_code == 404
    assert client.get("/api/my/activities", headers=auth(host)).json()[0]["status"] == "cancelled"


def test_validation_errors_omit_input_and_reject_blank_fields(client):
    secret = "private"
    registration = client.post("/api/auth/register", json={
        "email": "blank@example.test", "name": "   ", "password": secret,
    })
    assert registration.status_code == 422
    assert secret not in registration.text
    assert set(registration.json()["fields"]) == {"name", "password"}
    assert isinstance(registration.json()["detail"], str)

    host = register(client, "validation@example.test", "Організатор")
    profile = client.put("/api/me", headers=auth(host), json={"name": "  "})
    assert profile.status_code == 422
    assert "name" in profile.json()["fields"]

    category = client.get("/api/categories").json()[0]["id"]
    activity = client.post("/api/activities", headers=auth(host), json={
        "title": "    ", "city": "  ", "category_id": category, "max_participants": 2,
        "starts_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
    })
    assert activity.status_code == 422
    assert set(activity.json()["fields"]) == {"title", "city"}


def test_activity_round_trip_retains_instant_across_offsets(client):
    host = register(client, "timezone@example.test", "Організатор")
    category = client.get("/api/categories").json()[0]["id"]
    values = {"title": "Перевірка часу", "city": "Львів", "category_id": category,
              "starts_at": "2031-03-30T04:30:00+03:00", "max_participants": 3}
    activity = client.post("/api/activities", headers=auth(host), json=values).json()
    assert activity["starts_at"] == "2031-03-30T01:30:00Z"

    values["starts_at"] = "2031-10-26T03:30:00+02:00"
    updated = client.put(f"/api/activities/{activity['id']}", headers=auth(host), json=values)
    assert updated.status_code == 200
    assert updated.json()["starts_at"] == "2031-10-26T01:30:00Z"
    params = {"from_date": "2031-10-26T03:30:00+02:00", "to_date": "2031-10-26T01:30:00Z"}
    assert [row["id"] for row in client.get("/api/activities", params=params).json()] == [activity["id"]]


def test_literal_search_and_offset_pages(client):
    from sqlalchemy import event

    host = auth(register(client, "page-host@example.test", "Організатор"))
    guest = auth(register(client, "page-guest@example.test", "Учасник"))
    category = client.get("/api/categories").json()[0]["id"]
    values = {
        "city": "Львів", "category_id": category, "max_participants": 2,
        "starts_at": (utc_now() + timedelta(days=2)).isoformat(),
    }

    def create(title):
        response = client.post("/api/activities", headers=host, json=dict(values, title=title))
        assert response.status_code == 201
        return response.json()["id"]

    special = create(r"25%_\off")
    ordinary = create("Ordinary event")
    third = create("Third event")
    for needle in ("%", "_", "\\"):
        assert [row["id"] for row in client.get("/api/activities", params={"q": needle}).json()] == [special]
    for key in ("q", "city"):
        assert client.get("/api/activities", params={key: "a" * 101}).status_code == 422
    assert client.get("/api/activities?limit=51").status_code == 422
    assert client.get("/api/activities?offset=9999999999999999999999").status_code == 422
    assert isinstance(client.get("/api/activities").json(), list)

    db_engine = client.testing_session.kw["bind"]
    statements = []

    def record(*_):
        statements.append(1)

    event.listen(db_engine, "before_cursor_execute", record)
    try:
        first = client.get("/api/activities?limit=1").json()
        small_count = len(statements)
        statements.clear()
        whole_page = client.get("/api/activities?paginate=true").json()
        assert len(statements) == small_count
    finally:
        event.remove(db_engine, "before_cursor_execute", record)
    assert [row["id"] for row in whole_page["items"]] == [special, ordinary, third]
    assert whole_page["next_offset"] is None
    assert first["items"][0]["id"] == special and first["next_offset"] == 1
    second = client.get("/api/activities?limit=1&offset=1").json()
    assert second["items"][0]["id"] == ordinary

    request = client.post(f"/api/activities/{special}/requests", headers=guest, json={}).json()
    assert client.patch(f"/api/requests/{request['id']}", headers=host, json={"status": "accepted"}).status_code == 200
    assert client.get("/api/activities?limit=1&spots=true").json()["items"][0]["id"] == ordinary
    assert client.get("/api/my/activities?limit=1", headers=host).json()["next_offset"] == 1
    assert client.get("/api/my/requests?limit=1", headers=guest).json()["items"][0]["id"] == request["id"]
    assert client.get("/api/chats?limit=1", headers=guest).json()["items"][0]["activity"]["id"] == special


def test_static_revalidation_and_activity_shell(client):
    path = "/static/app.js"
    first = client.get(path)
    assert first.status_code == 200 and first.headers["cache-control"] == "no-cache"
    repeated = client.get(path, headers={"If-None-Match": first.headers["etag"]})
    assert repeated.status_code == 304 and repeated.headers["cache-control"] == "no-cache"
    shell = client.get("/activities/123")
    assert shell.status_code == 200 and shell.content == client.get("/").content
    assert shell.headers["cache-control"] == "no-cache"
    assert client.get("/activities/invalid").status_code == 422
    assert client.get("/api/activities/123").status_code == 404


@pytest.mark.parametrize("environment, expected", [("", 404), ("production", 404), ("development", 200)])
def test_api_documentation_is_opt_in(environment, expected):
    import os
    import subprocess
    import sys

    code = """
from fastapi.testclient import TestClient
from app.main import app
client = TestClient(app)
assert [client.get(path).status_code for path in ('/docs', '/redoc', '/openapi.json')] == [EXPECTED] * 3
"""
    subprocess.run([sys.executable, "-c", code.replace("EXPECTED", str(expected))],
                   env=dict(os.environ, LINKUP_ENV=environment, DATABASE_URL="sqlite://"),
                   check=True)
