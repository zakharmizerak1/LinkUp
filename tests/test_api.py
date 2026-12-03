import pytest
from alembic import command
from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.database import create_database_engine, get_db, prepare_sqlite
from app.main import app
import app.main as main
from app.models import Category, Interest, goals
from tests.browser import browser_like, mail_token, register_verified, session_token

def utc_now(): return datetime.now(timezone.utc).replace(tzinfo=None)

@pytest.fixture(params=["sqlite", "postgresql"])
def client(request, monkeypatch):
    if request.param == "sqlite":
        engine = create_database_engine("sqlite://", poolclass=StaticPool)
        prepare_sqlite(engine)
    else:
        engine = request.getfixturevalue("postgres_engine")
        command.upgrade(request.getfixturevalue("alembic_config"), "head")
    TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr(main, "prepare_sqlite", lambda: None)
    def override_db():
        db=TestingSession()
        try: yield db
        finally: db.close()
    app.dependency_overrides[get_db]=override_db
    with TestingSession() as db:
        db.add_all([Category(name="Спорт"),Category(name="Кіно"),Interest(name="Футбол")]);db.commit()
    with TestClient(app) as c:
        c.testing_session=TestingSession
        browser_like(c)
        yield c
    app.dependency_overrides.clear()
    if request.param == "sqlite":
        engine.dispose()

def register(client,email,name):
    response=register_verified(client,{"name":name,"email":email,"password":"password123","city":"Львів"})
    return session_token(client,response)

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
    # Повторна реєстрація: така сама нейтральна відповідь, а власник отримує лист «акаунт уже існує».
    again=client.post("/api/auth/register",json={"name":"Other","email":"one@example.com","password":"password456"})
    assert again.status_code==202 and again.json()==client.post("/api/auth/register",json={"name":"New","email":"fresh@example.com","password":"password456"}).json()
    assert mail_token("one@example.com","exists")
    assert client.post("/api/auth/login",json={"email":"one@example.com","password":"password456"}).status_code==401

def test_admin_access_and_logout_revokes_token(client):
    response=register_verified(client,{"name":"Адмін","email":"admin@example.com","password":"password123","city":"Львів","role":"admin"})
    assert response.json()["user"]["role"]=="user"
    token=session_token(client,response)
    assert client.get("/api/admin/overview",headers=auth(token)).status_code==403
    with client.testing_session() as db:
        from app.models import User
        admin=db.scalar(select(User).where(User.email=="admin@example.com"));admin.role="admin";db.commit()
    admin_token=session_token(client,client.post("/api/auth/login",json={"email":"admin@example.com","password":"password123"}))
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
    assert client.post("/api/auth/register",json={"name":"Короткий","email":"short@example.com","password":"tiny"}).status_code==422
    for _ in range(8):
        assert client.post("/api/auth/login",json={"email":"nobody@example.com","password":"wrong"}).status_code==401
    assert client.post("/api/auth/login",json={"email":"nobody@example.com","password":"wrong"}).status_code==429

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
    invalid = client.get("/activities/invalid")  # некоректна пряма адреса — HTML-сторінка «не знайдено»
    assert invalid.status_code == 404 and invalid.headers["content-type"].startswith("text/html")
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
                   env=dict(os.environ, LINKUP_ENV=environment, DATABASE_URL="sqlite://",
                            LINKUP_MAIL_BACKEND="memory" if environment == "development" else "smtp",
                            LINKUP_SMTP_HOST="smtp.example", LINKUP_PUBLIC_URL="https://linkup.example"),
                   check=True)


def test_integrated_profiles_friendship_and_direct_chat(client):
    host = auth(register(client, "integration-host@example.test", "Host Person"))
    friend = auth(register(client, "integration-friend@example.test", "Friend Person"))
    outsider = auth(register(client, "integration-other@example.test", "Other Person"))
    host_id = client.get("/api/me", headers=host).json()["id"]
    assert client.get("/people").status_code == client.get("/friends").status_code == 200
    friend_id = client.get("/api/me", headers=friend).json()["id"]
    assert client.get(f"/api/users/{friend_id}").status_code == 401
    assert client.get("/api/users").status_code == 401
    assert client.get(f"/api/users/{friend_id}", headers=host).status_code == 404
    with client.testing_session() as db:
        goal_id = db.scalar(goals.insert().values(name="Find company").returning(goals.c.id))
        db.commit()
    assert client.get("/api/goals").json() == [{"id": goal_id, "name": "Find company"}]
    response = client.put("/api/me/onboarding", headers=host, json={"name": "Host Person"})
    assert response.json()["code"] == "validation_error" and "birth_date" in response.json()["fields"]
    response = client.put("/api/me/onboarding", headers=host, json={
        "name": "Host Person", "gender": "unknown", "birth_date": "2000-01-01",
        "preferences": {"age_min": 50, "age_max": 20},
    })
    assert response.status_code == 422
    assert set(response.json()["fields"]) == {"gender", "preferences.age_max"}
    for headers, name in ((host, "Host Person"), (friend, "Friend Person")):
        response = client.put("/api/me/onboarding", headers=headers, json={
            "name": name, "birth_date": "2000-01-01", "interest_ids": [1], "goal_ids": [goal_id],
            "gender": "other", "preferences": {"activity_format": "mixed"},
        })
        assert response.status_code == 200, response.text
    owner_profile = client.get("/api/me", headers=friend).json()
    assert owner_profile["birth_date"] == "2000-01-01" and owner_profile["goal_ids"] == [goal_id]
    assert owner_profile["gender"] == "other" and owner_profile["preferences"]["activity_format"] == "mixed"
    card = client.get(f"/api/users/{friend_id}", headers=host).json()
    assert card == {"id": friend_id, "name": "Friend Person", "bio": "", "age": None, "district_id": None,
                    "review_count": 0, "average_rating": None, "avatar_url": None}
    assert client.get("/api/users?q=Friend&interest_ids=1", headers=host).json()["items"] == [
        {k: v for k, v in card.items() if k not in {"review_count", "average_rating"}}]
    assert client.get("/api/recommendations/users", headers=host).json()["items"][0]["match_percent"] == 100
    assert client.post("/api/chats/direct", headers=host, json={"user_id": friend_id}).status_code == 404
    assert client.post("/api/friendships", headers=host, json={"user_id": friend_id}).json() == {"status": "pending"}
    assert client.patch(f"/api/friendships/{host_id}", headers=friend, json={"action": "accept"}).status_code == 200
    chat = client.post("/api/chats/direct", headers=host, json={"user_id": friend_id}).json()["conversation_id"]
    path = f"/api/chats/direct/{chat}/messages"
    unauthorized = client.get(path, headers=outsider)
    assert unauthorized.status_code == 404 and unauthorized.json()["code"] == "not_found"
    assert client.post(path, headers=host, json={"body": "  Hello  "}).status_code == 201
    latest = client.get(path, headers=friend).json()[0]
    assert latest["body"] == "Hello"
    assert client.get("/api/me/unread", headers=friend).json()["direct_messages"] == 1
    direct_read = f"/api/chats/direct/{chat}/read"
    assert client.put(direct_read, headers=outsider, json={"through_id": latest["id"]}).status_code == 404
    assert client.put(direct_read, headers=friend, json={"through_id": latest["id"]}).status_code == 204
    assert client.get("/api/me/unread", headers=friend).json()["direct_messages"] == 0
    assert client.put(f"/api/me/blocks/{host_id}", headers=friend).status_code == 204
    assert client.get(f"/api/users/{friend_id}", headers=host).status_code == 404
    assert client.get("/api/recommendations/users", headers=host).json()["items"] == []
    assert client.get("/api/chats/direct", headers=host).json()["items"] == []
    assert client.get(path, headers=host).status_code == 404
    assert client.post(path, headers=friend, json={"body": "No delivery"}).status_code == 404


def test_integrated_private_activity_radius_and_group_access(client):
    host = auth(register(client, "geo-host@example.test", "Host Person"))
    member = auth(register(client, "geo-member@example.test", "Member Person"))
    other = auth(register(client, "geo-other@example.test", "Other Person"))
    host_id = client.get("/api/me", headers=host).json()["id"]
    member_id = client.get("/api/me", headers=member).json()["id"]
    result = client.post("/api/activities", headers=host, json={
        "title": "Private place", "city": "Lviv", "category_id": 1,
        "starts_at": (utc_now() + timedelta(days=3)).isoformat(), "max_participants": 4,
        "visibility": "private", "latitude": 49.84, "longitude": 24.03,
        "location": "Exact address",
    })
    assert result.status_code == 201, result.text
    path = f"/api/activities/{result.json()['id']}"
    radius = "/api/activities?sort=distance&lat=49.84&lon=24.03&radius_km=1&limit=1"
    assert client.get(radius).status_code == 401
    assert client.get("/api/activities?sort=distance", headers=host).status_code == 422
    assert client.get(path).status_code == 404
    assert client.get(path, headers=other).status_code == 404
    assert client.get("/api/activities?paginate=true", headers=other).json() == {"items": [], "next_offset": None}
    assert client.get(radius, headers=other).json() == {"items": [], "next_offset": None}
    assert client.post(path + "/requests", headers=other, json={}).status_code == 404
    invitation = path + f"/invitations/{member_id}"
    invite_list = path + "/invitations"
    assert client.get(invite_list, headers=other).status_code == 404
    assert client.put(invitation, headers=host).status_code == 204
    assert client.get(invite_list, headers=member).status_code == 404
    assert client.get(invite_list, headers=host).json()["items"][0]["user_id"] == member_id
    assert client.get(path, headers=member).json()["location"] is None
    assert client.get(radius, headers=member).json() == {"items": [], "next_offset": None}
    assert client.put(f"/api/me/favorites/{result.json()['id']}", headers=member).status_code == 204
    assert client.delete(invitation, headers=host).status_code == 204
    assert client.get(invite_list, headers=host).json()["items"] == []
    assert client.get("/api/me/favorites", headers=member).json()["items"] == []
    assert client.get(path, headers=member).status_code == 404
    client.put(invitation, headers=host)
    request_id = client.post(path + "/requests", headers=member, json={}).json()["id"]
    assert client.patch(f"/api/requests/{request_id}", headers=host, json={"status": "accepted"}).status_code == 200
    assert client.get(radius, headers=member).json()["items"][0]["distance_km"] == pytest.approx(0)
    chat_id = client.get("/api/chats", headers=host).json()[0]["conversation_id"]
    chat = f"/api/chats/{chat_id}/messages"
    assert client.get(chat, headers=other).status_code == 404
    assert client.post(chat, headers=host, json={"body": "Group message"}).status_code == 201
    assert client.get(chat, headers=member).json()[0]["body"] == "Group message"
    assert client.put(f"/api/me/blocks/{host_id}", headers=member).status_code == 204
    assert client.get(path, headers=member).status_code == 404
    assert client.get(radius, headers=member).json()["items"] == []
    assert client.get("/api/chats", headers=member).json() == []
    restricted = client.get("/api/chats?include_restricted=true", headers=member).json()
    assert restricted == [{"conversation_id": chat_id, "activity": None, "last_message": None}]
    assert client.get(chat, headers=member).json() == []
    assert client.post(chat, headers=member, json={"body": "Message to group"}).status_code == 201
    assert client.get(chat, headers=host).json()[0]["body"] == "Group message"


def test_engagement_notifications_and_moderation(client):
    from sqlalchemy import update
    from app.models import Activity, User

    host = auth(register(client, "e-host@example.test", "Host Person"))
    member = auth(register(client, "e-member@example.test", "Member Person"))
    admin = auth(register(client, "e-admin@example.test", "Admin Person"))
    host_id = client.get("/api/me", headers=host).json()["id"]
    member_id = client.get("/api/me", headers=member).json()["id"]
    admin_id = client.get("/api/me", headers=admin).json()["id"]
    with client.testing_session() as db:
        db.execute(update(User).where(User.id == admin_id).values(role="admin"))
        db.commit()
    for headers, name in ((host, "Host Person"), (member, "Member Person")):
        assert client.put("/api/me/onboarding", headers=headers, json={
            "name": name, "birth_date": "2000-01-01",
        }).status_code == 200
    res = client.post("/api/activities", headers=host, json={
        "title": "Engagement test", "city": "Lviv", "category_id": 1, "max_participants": 4,
        "starts_at": (utc_now() + timedelta(days=3)).isoformat(),
    })
    activity_id = res.json()["id"]
    activity = f"/api/activities/{activity_id}"
    request_id = client.post(activity + "/requests", headers=member, json={}).json()["id"]
    items = client.get("/api/notifications?unread=true", headers=host).json()["items"]
    assert [item["kind"] for item in items] == ["join_requested"]
    event = f"/api/notifications/{items[0]['event_id']}"
    assert client.patch(event, headers=member, json={"read": True}).status_code == 404
    assert client.patch(event, headers=host, json={"read": True}).status_code == 204
    assert client.get("/api/me/unread", headers=host).json()["notifications"] == 0
    assert client.patch(f"/api/requests/{request_id}", headers=host, json={"status": "accepted"}).status_code == 200
    chat_id = client.get("/api/chats", headers=host).json()[0]["conversation_id"]
    group = f"/api/chats/{chat_id}/messages"
    message = client.post(group, headers=host, json={"body": "For the group"}).json()
    assert client.get("/api/me/unread", headers=member).json()["group_messages"] == 1
    cursor_path = f"/api/chats/group/{chat_id}/read"
    assert client.put(cursor_path, headers=admin, json={"through_id": message["id"]}).status_code == 404
    assert client.put(cursor_path, headers=member, json={"through_id": message["id"]}).status_code == 204
    assert client.get("/api/me/unread", headers=member).json()["group_messages"] == 0
    review = {"subject_id": host_id, "rating": 5}
    assert client.post(activity + "/reviews", headers=member, json=review).status_code == 409
    with client.testing_session() as db:
        db.execute(update(Activity).where(Activity.id == activity_id).values(starts_at=utc_now() - timedelta(minutes=1)))
        db.commit()
    assert client.post(activity + "/complete", headers=host).status_code == 204
    assert client.post(activity + "/reviews", headers=member, json=review | {"subject_id": member_id}).status_code == 422
    res = client.post(activity + "/reviews", headers=member, json=review)
    assert res.status_code == 201, res.text
    review_id = res.json()["id"]
    assert client.post(activity + "/reviews", headers=member, json=review).json()["code"] == "duplicate_review"
    assert client.get(f"/api/users/{host_id}", headers=member).json()["average_rating"] == 5
    assert client.patch(f"/api/admin/reviews/{review_id}", headers=admin, json={
        "hidden": True, "reason": "Review moderation test",
    }).status_code == 204
    assert client.get(f"/api/users/{host_id}", headers=member).json()["review_count"] == 0
    report = {"target_activity_id": activity_id, "reason": "Report for review"}
    response = client.post("/api/reports", headers=member, json=report)
    assert response.status_code == 201, response.text
    assert client.post("/api/reports", headers=member, json=report).json()["code"] == "duplicate_report"
    report_id = response.json()["id"]
    assert client.get("/api/me/reports", headers=host).json()["items"] == []
    assert client.get("/api/admin/reports", headers=member).status_code == 403
    assert client.patch(f"/api/admin/reports/{report_id}", headers=admin, json={
        "status": "in_review", "reason": "Claimed",
    }).status_code == 200
    assert client.patch(f"/api/admin/reports/{report_id}", headers=admin, json={
        "status": "resolved", "reason": "Reviewed",
    }).status_code == 200
    assert client.patch(f"/api/admin/activities/{activity_id}/visibility", headers=admin, json={
        "hidden": True, "reason": "Hide test",
    }).status_code == 204
    assert client.get(activity, headers=member).status_code == 404
    assert client.get("/api/admin/statistics", headers=admin).json()["reports"] == {"resolved": 1}
    assert len(client.get("/api/admin/moderation-decisions", headers=admin).json()["items"]) == 4
