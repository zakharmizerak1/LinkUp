"""FR-012 history, FR-020 budget sort, FR-025 minimum match, FR-026 feed and FR-045 catalog management."""
from datetime import timedelta

from sqlalchemy import select

from app.database import utc_now
import pytest

from app.models import Activity, Category, Interest, User

from .conftest import auth, register


@pytest.fixture(autouse=True)
def more_lookups(client):
    """The shared fixture seeds one interest and two categories; these tests need IDs 1–5 and 1–3."""
    with client.session_factory() as db:
        db.add_all([Interest(name=n) for n in ("Біг", "Музика", "Ігри", "Танці")] + [Category(name="Настолки")])
        db.commit()


def onboard(client, token, interests, *, categories=(), history=False, show_interests=True):
    body = {"name": "Тест", "birth_date": "1999-05-05", "interest_ids": list(interests),
            "preferred_category_ids": list(categories),
            "visibility": {"show_interests": show_interests, "show_history": history}}
    assert client.put("/api/me/onboarding", headers=auth(token), json=body).status_code == 200


def me_id(client, token):
    return client.get("/api/me", headers=auth(token)).json()["id"]


def plan(client, token, title, *, budget=None, category=1, days=2):
    body = {"title": title, "category_id": category, "city": "Львів", "max_participants": 4,
            "starts_at": (utc_now() + timedelta(days=days)).isoformat()}
    if budget is not None:
        body["budget"] = budget
    response = client.post("/api/activities", headers=auth(token), json=body)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def complete_with(client, host, member, title):
    aid = plan(client, host, title)
    req = client.post(f"/api/activities/{aid}/requests", headers=auth(member), json={"message": ""}).json()
    assert client.patch(f"/api/requests/{req['id']}", headers=auth(host), json={"status": "accepted"}).status_code == 200
    with client.session_factory() as db:
        db.get(Activity, aid).starts_at = utc_now() - timedelta(hours=2)
        db.commit()
    assert client.post(f"/api/activities/{aid}/complete", headers=auth(host)).status_code == 204
    return aid


def test_history_respects_show_history_blocks_and_privacy(client):
    host, member, viewer = (register(client, f"{n}@example.com", n) for n in ("host", "member", "viewer"))
    onboard(client, host, [1], history=True)
    onboard(client, member, [1], history=False)
    onboard(client, viewer, [1])
    aid = complete_with(client, host, member, "Завершений план")
    host_id, member_id = me_id(client, host), me_id(client, member)
    page = client.get(f"/api/users/{host_id}/activities", headers=auth(viewer)).json()
    assert [a["id"] for a in page["items"]] == [aid]
    assert page["items"][0]["location"] is None and page["items"][0]["participants"] == []
    assert client.get(f"/api/users/{member_id}/activities", headers=auth(viewer)).status_code == 404, "history hidden"
    assert client.get(f"/api/users/{member_id}/activities", headers=auth(member)).json()["items"][0]["id"] == aid, "owner sees own"
    assert client.put(f"/api/me/blocks/{me_id(client, viewer)}", headers=auth(host)).status_code == 204
    assert client.get(f"/api/users/{host_id}/activities", headers=auth(viewer)).status_code == 404, "block hides history"


def test_budget_sort_puts_cheapest_first_and_unpriced_last(client):
    host = register(client, "host@example.com", "Організатор")
    for title, budget, days in (("Без ціни", None, 1), ("Дорого", 500, 2), ("Дешево", 50, 3)):
        plan(client, host, title, budget=budget, days=days)
    titles = [a["title"] for a in client.get("/api/activities", params={"sort": "budget"}).json()]
    assert titles == ["Дешево", "Дорого", "Без ціни"]


def test_min_match_filters_by_jaccard_of_visible_interests(client):
    me, close, far, hidden = (register(client, f"{n}@example.com", n) for n in ("me", "close", "far", "hidden"))
    onboard(client, me, [1, 2])
    onboard(client, close, [1, 2])          # J = 2/2 = 100
    onboard(client, far, [1, 3, 4])         # J = 1/4 = 25
    onboard(client, hidden, [1, 2], show_interests=False)

    def found(minimum):
        items = client.get("/api/users", headers=auth(me), params={"min_match": minimum}).json()["items"]
        return {p["id"] for p in items}

    close_id, far_id = me_id(client, close), me_id(client, far)
    assert found(50) == {close_id}
    assert found(25) == {close_id, far_id}, "hidden interests never count toward a match"
    assert client.get("/api/users", headers=auth(me), params={"min_match": 0}).status_code == 422


def test_feed_suggests_preferred_categories_and_like_minded_hosts(client):
    me, host, stranger = (register(client, f"{n}@example.com", n) for n in ("me", "host", "stranger"))
    onboard(client, me, [1], categories=[2])
    onboard(client, host, [1])
    onboard(client, stranger, [5])
    by_interest = plan(client, host, "Від однодумця", category=1)
    by_category = plan(client, stranger, "Улюблена категорія", category=2)
    plan(client, stranger, "Чужа тема", category=3)
    mine = plan(client, me, "Мій план", category=2)
    ids = [a["id"] for a in client.get("/api/recommendations/activities", headers=auth(me)).json()["items"]]
    assert ids == [by_category, by_interest] and mine not in ids
    client.post(f"/api/activities/{by_category}/requests", headers=auth(me), json={"message": ""})
    after = [a["id"] for a in client.get("/api/recommendations/activities", headers=auth(me)).json()["items"]]
    assert by_category not in after


def test_admin_catalog_management(client):
    admin = register(client, "admin@example.com", "Адмін")
    member = register(client, "member@example.com", "Учасник")
    with client.session_factory() as db:
        db.scalar(select(User).where(User.email == "admin@example.com")).role = "admin"
        db.commit()
    created = client.post("/api/admin/catalog/interests", headers=auth(admin), json={"name": "  Скелелазіння  "})
    assert created.status_code == 201 and created.json()["name"] == "Скелелазіння"
    iid = created.json()["id"]
    assert client.post("/api/admin/catalog/interests", headers=auth(admin), json={"name": "Скелелазіння"}).status_code == 409
    assert client.post("/api/admin/catalog/interests", headers=auth(member), json={"name": "Хак"}).status_code == 403
    assert any(i["id"] == iid for i in client.get("/api/interests").json())
    assert client.patch(f"/api/admin/catalog/interests/{iid}", headers=auth(admin), json={"archived": True}).status_code == 200
    assert all(i["id"] != iid for i in client.get("/api/interests").json()), "archived values leave the public list"
    catalog = client.get("/api/admin/catalog", headers=auth(admin)).json()
    assert any(i["id"] == iid and i["archived"] for i in catalog["interests"])
    assert client.patch("/api/admin/catalog/categories/999999", headers=auth(admin), json={"name": "Нова"}).status_code == 404


def test_owner_sees_own_public_card_but_not_in_search(client):
    """«Як мене бачать інші»: власна картка доступна, але власник не потрапляє у власний пошук."""
    me = register(client, "me@example.com", "Ярема")
    onboard(client, me, [1])
    mine = me_id(client, me)
    card = client.get(f"/api/users/{mine}", headers=auth(me))
    assert card.status_code == 200 and card.json()["id"] == mine
    assert "email" not in card.json() and "birth_date" not in card.json()
    assert all(p["id"] != mine for p in client.get("/api/users", headers=auth(me)).json()["items"])
