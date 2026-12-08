"""Профіль, аватар, пошук людей за віком, районом та інтересами."""

import io

import pytest
from PIL import Image
from sqlalchemy.orm import Session

from backend import config

from .conftest import login, register, sql


def png_bytes(size=(64, 64)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, "yellow").save(buffer, "PNG")
    return buffer.getvalue()


def test_update_profile_with_interests():
    client = register()
    response = client.put("/api/me", json={"name": "Оновлений", "birth_date": "1999-02-03", "district_id": 3,
                                           "bio": "Привіт", "interest_ids": [1, 3, 3]})
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "Оновлений"
    assert sorted(body["interest_ids"]) == [1, 3]


def test_unknown_interest_is_rejected_by_foreign_key():
    client = register()
    response = client.put("/api/me", json={"name": "Тест", "birth_date": "1999-02-03", "interest_ids": [9999]})
    assert response.status_code == 422


def test_public_profile_hides_private_fields():
    viewer = register()
    person = viewer.get("/api/users/1").json()
    assert person["name"] == "Олена"
    assert "email" not in person and "birth_date" not in person and "password_hash" not in person
    assert isinstance(person["age"], int)
    assert person["friendship"] == "none"


def test_search_requires_login(guest):
    assert guest.get("/api/users").status_code == 401


def test_search_by_interest_sorted_by_match():
    viewer = register()
    viewer.put("/api/me", json={"name": "Кіноман", "birth_date": "2000-01-01", "interest_ids": [3, 12]})
    items = viewer.get("/api/users", params={"interest_id": [3, 12]}).json()["items"]
    percents = [item["match_percent"] for item in items]
    assert percents == sorted(percents, reverse=True)
    # Софія {кіно, книги, музика} і я {кіно, книги}: 2 / 3 → 67 %.
    sofia = next(item for item in items if item["id"] == 5)
    assert sofia["match_percent"] == 67
    assert all(set(item["interest_ids"]) & {3, 12} for item in items)
    assert viewer.user["id"] not in [item["id"] for item in items]


def test_search_by_age_and_district():
    viewer = register()
    items = viewer.get("/api/users", params={"min_age": 20, "max_age": 25, "district_id": 1}).json()["items"]
    assert items
    assert all(20 <= item["age"] <= 25 and item["district_id"] == 1 for item in items)


def test_blocked_people_are_hidden_from_search():
    hidden = register(name="Прихований")
    sql("UPDATE users SET is_blocked = true WHERE id = %s", hidden.user["id"])
    viewer = register()
    ids = [item["id"] for item in viewer.get("/api/users", params={"limit": 50}).json()["items"]]
    assert hidden.user["id"] not in ids


def test_avatar_upload_is_reencoded():
    client = register()
    response = client.post("/api/me/avatar", content=png_bytes(), headers={"Content-Type": "image/png"})
    assert response.status_code == 200
    assert response.json()["has_avatar"] is True
    image = client.get(f"/api/users/{client.user['id']}/avatar")
    assert image.headers["content-type"] == "image/webp"
    assert Image.open(io.BytesIO(image.content)).format == "WEBP"
    assert client.delete("/api/me/avatar").json()["has_avatar"] is False


def test_avatar_rejects_non_images_and_large_files():
    client = register()
    fake = client.post("/api/me/avatar", content=b"<svg onload=alert(1)>", headers={"Content-Type": "image/svg+xml"})
    assert fake.status_code == 422
    huge = client.post("/api/me/avatar", content=b"0" * (5 * 1024 * 1024 + 1))
    assert huge.status_code == 413


def test_avatar_dimensions_are_checked_before_decoding():
    """4100 × 4100 = 16,8 млн пікселів > ліміту 4000 × 4000. Файл PNG при цьому маленький."""
    client = register()
    media_before = set(config.MEDIA_DIR.glob("*.webp")) if config.MEDIA_DIR.exists() else set()
    response = client.post("/api/me/avatar", content=png_bytes((4100, 4100)), headers={"Content-Type": "image/png"})
    assert response.status_code == 422
    assert "4000" in response.json()["detail"]
    assert set(config.MEDIA_DIR.glob("*.webp")) == media_before  # файл не з'явився


def test_avatar_file_is_removed_when_transaction_fails(monkeypatch):
    client = register()
    media_before = set(config.MEDIA_DIR.glob("*.webp")) if config.MEDIA_DIR.exists() else set()

    def broken_commit(self):
        raise RuntimeError("БД недоступна")

    monkeypatch.setattr(Session, "commit", broken_commit)
    with pytest.raises(RuntimeError):
        client.post("/api/me/avatar", content=png_bytes(), headers={"Content-Type": "image/png"})
    assert set(config.MEDIA_DIR.glob("*.webp")) == media_before


def test_avatar_requires_login(guest):
    login("olena@demo.linkup")
    assert guest.get("/api/users/1/avatar").status_code == 401
