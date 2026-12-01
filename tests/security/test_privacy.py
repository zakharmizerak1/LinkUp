"""H-01 / SEC-004: participant names, exact address and coordinates are for the host and accepted members only.

Covers every API that serialises an activity: catalogue, detail, "my requests", chats list and admin list,
and the search oracle on the private `location` field. Access must end once a member leaves or is removed.
"""
import pytest
from sqlalchemy import select

from app.models import User

from .conftest import auth, create_activity, register

SECRET_ADDRESS = "вул. Таємна, 7, кв. 12"
LAT, LON = 49.8397, 24.0297


@pytest.fixture
def private_world(client, world):
    aid = world["activity"]["id"]
    payload = {**{k: world["activity"][k] for k in ("title", "description", "city", "max_participants")},
               "category_id": world["activity"]["category"]["id"], "starts_at": world["activity"]["starts_at"],
               "location": SECRET_ADDRESS, "latitude": LAT, "longitude": LON}
    assert client.put(f"/api/activities/{aid}", headers=auth(world["host"]), json=payload).status_code == 200
    admin = register(client, "admin@example.com", "Адмін")
    with client.session_factory() as db:
        db.scalar(select(User).where(User.email == "admin@example.com")).role = "admin"
        db.commit()
    return {**world, "admin": admin, "aid": aid}


def is_private_view(data):
    return (data["location"] == SECRET_ADDRESS and data["latitude"] == LAT and data["longitude"] == LON
            and {p["name"] for p in data["participants"]} == {"Організатор", "Учасник"} and data["details_visible"])


def is_public_view(data):
    return (data["location"] is None and data["latitude"] is None and data["longitude"] is None
            and data["participants"] == [] and data["host"]["name"] == "Організатор" and data["details_visible"] is False
            and data["participant_count"] == 2 and data["city"] == "Львів")


def headers_for(world, actor):
    return auth(world[actor]) if actor != "guest" else {}


@pytest.mark.parametrize("actor", ["host", "member"])
def test_host_and_accepted_member_see_private_details(client, private_world, actor):
    detail = client.get(f"/api/activities/{private_world['aid']}", headers=headers_for(private_world, actor)).json()
    listed = next(a for a in client.get("/api/activities", headers=headers_for(private_world, actor)).json() if a["id"] == private_world["aid"])
    assert is_private_view(detail) and is_private_view(listed)


@pytest.mark.parametrize("actor", ["guest", "outsider", "pending", "admin"])
def test_everyone_else_sees_only_count_and_area(client, private_world, actor):
    detail = client.get(f"/api/activities/{private_world['aid']}", headers=headers_for(private_world, actor))
    listed = next(a for a in client.get("/api/activities", headers=headers_for(private_world, actor)).json() if a["id"] == private_world["aid"])
    assert is_public_view(detail.json()) and is_public_view(listed)
    assert SECRET_ADDRESS not in detail.text and "Учасник" not in detail.text


def test_admin_list_uses_public_projection(client, private_world):
    response = client.get("/api/admin/activities", headers=auth(private_world["admin"]))
    assert response.status_code == 200
    assert SECRET_ADDRESS not in response.text and "Учасник" not in response.text


def test_rejected_applicant_sees_public_view(client, private_world):
    host = private_world["host"]
    assert client.patch(f"/api/requests/{private_world['pending_request_id']}", headers=auth(host), json={"status": "rejected"}).status_code == 200
    data = client.get(f"/api/activities/{private_world['aid']}", headers=auth(private_world["pending"])).json()
    assert is_public_view(data) and data["my_request_status"] == "rejected"


def test_my_requests_projection_follows_membership(client, private_world):
    pending = client.get("/api/my/requests", headers=auth(private_world["pending"])).json()
    assert is_public_view(pending[0]["activity"])
    member = client.get("/api/my/requests", headers=auth(private_world["member"])).json()
    assert is_private_view(member[0]["activity"])


@pytest.mark.parametrize("how", ["left", "removed"])
def test_access_ends_when_member_leaves_or_is_removed(client, private_world, how):
    aid = private_world["aid"]
    member_id = client.get("/api/me", headers=auth(private_world["member"])).json()["id"]
    actor = private_world["member"] if how == "left" else private_world["host"]
    assert client.delete(f"/api/activities/{aid}/participants/{member_id}", headers=auth(actor)).status_code == 204
    member = auth(private_world["member"])
    data = client.get(f"/api/activities/{aid}", headers=member).json()
    assert data["location"] is None and data["latitude"] is None and data["participants"] == []
    assert data["host"]["name"] == "Організатор" and data["details_visible"] is False
    assert data["my_request_status"] == how
    assert SECRET_ADDRESS not in client.get("/api/my/requests", headers=member).text
    assert all(c["activity"]["id"] != aid for c in client.get("/api/chats", headers=member).json())
    assert client.get(f"/api/chats/{private_world['conversation_id']}/messages", headers=member).status_code == 404


def test_search_cannot_probe_the_private_address(client, private_world):
    for actor in ("guest", "outsider"):
        found = client.get("/api/activities", params={"q": "Таємна"}, headers=headers_for(private_world, actor)).json()
        assert found == []
    assert len(client.get("/api/activities", params={"q": "Футбол"}).json()) == 1


def test_chat_list_shows_private_view_only_to_members(client, private_world):
    chats = client.get("/api/chats", headers=auth(private_world["member"])).json()
    assert is_private_view(next(c for c in chats if c["activity"]["id"] == private_world["aid"])["activity"])
    assert client.get("/api/chats", headers=auth(private_world["outsider"])).json() == []


def test_new_activity_response_is_private_for_its_host(client):
    host = register(client, "solo@example.com")
    created = create_activity(client, host, location=SECRET_ADDRESS)
    assert created["location"] == SECRET_ADDRESS and created["details_visible"] is True
    assert client.get(f"/api/activities/{created['id']}").json()["location"] is None


# --- Integration with main 3582ff4: batched serializer, pagination, admin moderation log ---

PAGE = {"paginate": "true", "limit": 1, "offset": 0}


@pytest.mark.parametrize("actor", ["guest", "outsider", "pending"])
def test_paginated_catalogue_uses_public_projection(client, private_world, actor):
    response = client.get("/api/activities", params=PAGE, headers=headers_for(private_world, actor))
    assert response.status_code == 200
    page = response.json()
    assert set(page) == {"items", "next_offset"} and len(page["items"]) == 1
    assert is_public_view(page["items"][0])
    assert SECRET_ADDRESS not in response.text and "Учасник" not in response.text


def test_paginated_catalogue_keeps_private_view_for_insiders(client, private_world):
    for actor in ("host", "member"):
        page = client.get("/api/activities", params=PAGE, headers=auth(private_world[actor])).json()
        assert is_private_view(page["items"][0])


def test_paginated_search_cannot_probe_the_private_address(client, private_world):
    for actor in ("guest", "outsider", "pending"):
        page = client.get("/api/activities", params={**PAGE, "q": "Таємна"}, headers=headers_for(private_world, actor)).json()
        assert page == {"items": [], "next_offset": None}


@pytest.mark.parametrize("path", ["/api/my/requests", "/api/chats"])
def test_paginated_personal_lists_follow_membership(client, private_world, path):
    pending = client.get(path, params=PAGE, headers=auth(private_world["pending"]))
    assert pending.status_code == 200 and SECRET_ADDRESS not in pending.text and "Учасник" not in pending.text
    member = client.get(path, params=PAGE, headers=auth(private_world["member"])).json()
    assert is_private_view(member["items"][0]["activity"])


def test_withdrawn_applicant_sees_public_view(client, private_world):
    pending = auth(private_world["pending"])
    assert client.patch(f"/api/requests/{private_world['pending_request_id']}", headers=pending, json={"status": "withdrawn"}).status_code == 200
    data = client.get(f"/api/activities/{private_world['aid']}", headers=pending).json()
    assert is_public_view(data) and data["my_request_status"] == "withdrawn" and "requests" not in data


def test_only_the_host_receives_the_application_list(client, private_world):
    aid = private_world["aid"]
    assert "requests" in client.get(f"/api/activities/{aid}", headers=auth(private_world["host"])).json()
    for actor in ("guest", "outsider", "pending", "member", "admin"):
        assert "requests" not in client.get(f"/api/activities/{aid}", headers=headers_for(private_world, actor)).json(), actor


def test_admin_moderation_log_carries_no_private_details(client, private_world):
    admin = auth(private_world["admin"])
    reason = "Порушення правил спільноти"
    assert client.request("DELETE", f"/api/admin/activities/{private_world['aid']}", headers=admin, json={"reason": reason}).status_code == 204
    log = client.get("/api/admin/actions", headers=admin)
    assert log.status_code == 200 and log.json()["items"][0]["reason"] == reason
    assert SECRET_ADDRESS not in log.text and "Учасник" not in log.text
    assert client.get("/api/admin/actions", headers=auth(private_world["member"])).status_code == 403
    # After cancellation an outsider still learns nothing private: either 404 or the public view.
    outsider = client.get(f"/api/activities/{private_world['aid']}", headers=auth(private_world["outsider"]))
    assert outsider.status_code == 404 or is_public_view(outsider.json())
    assert SECRET_ADDRESS not in outsider.text


def test_admin_cancel_requires_a_reason(client, private_world):
    admin = auth(private_world["admin"])
    url = f"/api/admin/activities/{private_world['aid']}"
    assert client.request("DELETE", url, headers=admin).status_code == 422
    assert client.request("DELETE", url, headers=admin, json={"reason": "   "}).status_code == 422
