"""FR-022: історія пошуку — згода, приватність критеріїв, межа 20 записів, видалення."""
import json

from sqlalchemy import select

from app.models import search_history

from .conftest import auth, register, reset_limits

URL = "/api/me/search-history"


def enable(client, token, enabled=True):
    response = client.put(f"{URL}/settings", headers=auth(token), json={"enabled": enabled})
    assert response.status_code == 200 and response.json() == {"enabled": enabled}


def record(client, token, params, kind="activities"):
    return client.post(URL, headers=auth(token), json={"kind": kind, "params": params})


def test_history_is_off_by_default_and_nothing_is_stored(client):
    token = register(client, "alice@example.com")
    assert client.get(URL, headers=auth(token)).json() == {"enabled": False, "limit": 20, "items": []}
    assert record(client, token, {"q": "кіно"}).status_code == 204
    with client.session_factory() as db:
        assert db.scalar(select(search_history.c.id)) is None


def test_criteria_are_whitelisted_without_coordinates_or_secrets(client):
    token = register(client, "alice@example.com")
    enable(client, token)
    saved = record(client, token, {
        "q": "  настолки ", "lat": 49.84191, "lon": 24.03153, "radius_km": "5", "category_id": "2",
        "token": "secret", "password": "x", "offset": 40, "sort": "budget", "spots": "1", "from": "2026-12-24",
    })
    assert saved.status_code == 201
    assert saved.json()["params"] == {"q": "настолки", "radius_km": 5, "category_id": 2, "sort": "budget",
                                     "spots": "1", "from": "2026-12-24"}
    with client.session_factory() as db:
        stored = db.scalar(select(search_history.c.criteria))
    assert "49.84" not in stored and "24.03" not in stored and "secret" not in stored
    people = record(client, token, {"interest_ids": [3, 1, 3, "x"], "age_min": 20, "activity_format": "<script>",
                                    "at_time": "18:30:00", "budget": "250.50"}, kind="people").json()
    assert people["params"] == {"interest_ids": [1, 3], "age_min": 20, "at_time": "18:30", "budget": "250.5"}
    assert record(client, token, {"lat": 1, "lon": 2}).status_code == 204, "nothing useful left → not stored"


def test_repeat_search_moves_to_top_and_the_limit_is_twenty_per_kind(client):
    token = register(client, "alice@example.com")
    enable(client, token)
    for i in range(25):
        reset_limits(client)
        assert record(client, token, {"q": f"пошук {i}"}).status_code == 201
    record(client, token, {"q": "люди"}, kind="people")
    items = client.get(URL, headers=auth(token), params={"kind": "activities"}).json()["items"]
    assert len(items) == 20 and items[0]["params"]["q"] == "пошук 24" and items[-1]["params"]["q"] == "пошук 5"
    again = record(client, token, {"q": "пошук 10"}).json()
    items = client.get(URL, headers=auth(token), params={"kind": "activities"}).json()["items"]
    assert len(items) == 20 and items[0]["id"] == again["id"], "a repeat search is an update, not a duplicate"
    assert len(client.get(URL, headers=auth(token), params={"kind": "people"}).json()["items"]) == 1


def test_entries_are_private_and_can_be_deleted_or_cleared(client):
    alice = register(client, "alice@example.com")
    bob = register(client, "bob@example.com")
    enable(client, alice)
    enable(client, bob)
    first = record(client, alice, {"q": "біг"}).json()
    record(client, alice, {"q": "футбол"}, kind="people")
    record(client, bob, {"q": "кава"})
    assert [i["params"]["q"] for i in client.get(URL, headers=auth(bob)).json()["items"]] == ["кава"]
    assert client.delete(f"{URL}/{first['id']}", headers=auth(bob)).status_code == 404, "no IDOR"
    assert client.delete(f"{URL}/{first['id']}", headers=auth(alice)).status_code == 204
    assert client.delete(URL, headers=auth(alice), params={"kind": "people"}).status_code == 204
    assert client.get(URL, headers=auth(alice)).json()["items"] == []
    assert len(client.get(URL, headers=auth(bob)).json()["items"]) == 1


def test_turning_history_off_erases_it(client):
    token = register(client, "alice@example.com")
    enable(client, token)
    record(client, token, {"q": "кіно"})
    enable(client, token, False)
    assert client.get(URL, headers=auth(token)).json()["items"] == []
    assert record(client, token, {"q": "театр"}).status_code == 204
    with client.session_factory() as db:
        assert db.scalar(select(search_history.c.id)) is None


def test_stored_criteria_are_canonical_json(client):
    token = register(client, "alice@example.com")
    enable(client, token)
    a = record(client, token, {"sort": "budget", "q": "кіно"}).json()
    b = record(client, token, {"q": "кіно", "sort": "budget"}).json()
    assert a["id"] == b["id"]
    with client.session_factory() as db:
        assert json.loads(db.scalar(select(search_history.c.criteria))) == {"q": "кіно", "sort": "budget"}
