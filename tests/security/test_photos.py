"""FR-014: фото профілю — перевірка формату, перекодування без метаданих, ліміти, порядок, доступ."""
from io import BytesIO

import pytest
from PIL import Image
from sqlalchemy import insert, select
from sqlalchemy.exc import IntegrityError

from app import media_storage, photos, security
from app.database import utc_now
from app.models import profile_photos

from .conftest import auth, register, reset_limits


@pytest.fixture(autouse=True)
def media_root(tmp_path, monkeypatch):
    monkeypatch.setattr(media_storage.storage, "root", tmp_path.resolve())
    return tmp_path


def image_bytes(fmt="JPEG", size=(400, 300), color=(200, 80, 40), **save):
    mode = "RGBA" if fmt == "PNG" else "RGB"
    out = BytesIO()
    Image.new(mode, size, color).save(out, fmt, **save)
    return out.getvalue()


def jpeg_with_gps_and_rotation():
    image = Image.new("RGB", (400, 300), (10, 120, 200))
    exif = Image.Exif()
    exif[0x0112] = 6  # Orientation: rotate 90° CW on display
    exif[0x010F] = "SecretCam"
    gps = exif.get_ifd(0x8825)
    gps[1], gps[2], gps[3], gps[4] = "N", (49.0, 50.0, 30.0), "E", (24.0, 1.0, 50.0)
    out = BytesIO()
    image.save(out, "JPEG", exif=exif)
    return out.getvalue()


def upload(client, token, data, kind="gallery", content_type="image/jpeg"):
    url = "/api/me/photos/avatar" if kind == "avatar" else "/api/me/photos"
    return client.post(url, content=data, headers={**auth(token), "Content-Type": content_type})


def complete_profile(client, token, name, show_photos=False):
    body = {"name": name, "birth_date": "1999-05-01", "visibility": {"show_photos": show_photos}}
    assert client.put("/api/me/onboarding", headers=auth(token), json=body).status_code == 200


def test_upload_reencodes_strips_metadata_and_applies_orientation(client, media_root):
    token = register(client, "alice@example.com", "Аліса")
    source = jpeg_with_gps_and_rotation()
    assert b"SecretCam" in source
    response = upload(client, token, source, kind="avatar")
    assert response.status_code == 201, response.text
    photo = response.json()
    assert (photo["width"], photo["height"]) == (300, 400), "EXIF orientation is applied before stripping"
    files = sorted(media_root.rglob("*.webp"))
    assert len(files) == 2 and not list(media_root.rglob("*.jpg"))
    for path in files:
        raw = path.read_bytes()
        assert b"SecretCam" not in raw and b"Exif" not in raw
        with Image.open(path) as stored:
            assert stored.format == "WEBP" and not stored.getexif() and "exif" not in stored.info and "icc_profile" not in stored.info
    served = client.get(photo["thumb_url"], headers=auth(token))
    assert served.status_code == 200 and served.headers["content-type"] == "image/webp"
    assert served.headers["cache-control"] == "private, no-cache" and served.headers["x-content-type-options"] == "nosniff"
    assert "sandbox" in served.headers["content-security-policy"]
    with Image.open(BytesIO(served.content)) as thumb:
        assert thumb.size == (photos.THUMB_SIDE, photos.THUMB_SIDE)
    cached = client.get(photo["thumb_url"], headers={**auth(token), "If-None-Match": served.headers["etag"]})
    assert cached.status_code == 304


def test_large_images_are_downscaled_and_transparent_png_is_flattened(client):
    token = register(client, "alice@example.com")
    photo = upload(client, token, image_bytes("PNG", (3000, 1500), (0, 0, 0, 0)), content_type="image/png").json()
    assert max(photo["width"], photo["height"]) == photos.FULL_SIDE


@pytest.mark.parametrize("data, status", [
    (b"<html><script>alert(1)</script></html>", 415),
    (b"GIF89a" + b"\0" * 100, 415),
    (b"", 422),
])
def test_unsupported_or_fake_files_are_rejected(client, data, status):
    token = register(client, "alice@example.com")
    response = upload(client, token, data)
    assert response.status_code == status and response.json()["code"] == "photo_rejected"


def test_gif_and_tiny_and_oversized_images_are_rejected(client):
    token = register(client, "alice@example.com")
    gif = BytesIO()
    Image.new("RGB", (300, 300)).save(gif, "GIF")
    assert upload(client, token, gif.getvalue(), content_type="image/gif").status_code == 415
    assert upload(client, token, image_bytes(size=(100, 100))).status_code == 422
    assert upload(client, token, image_bytes("PNG", (photos.MAX_SIDE + 1, 200)), content_type="image/png").status_code == 422
    frames = [Image.new("RGB", (300, 300), c) for c in ((255, 0, 0), (0, 255, 0))]
    animated = BytesIO()
    frames[0].save(animated, "WEBP", save_all=True, append_images=frames[1:])
    assert upload(client, token, animated.getvalue(), content_type="image/webp").status_code == 422


def test_body_size_is_capped_before_decoding(client, monkeypatch):
    token = register(client, "alice@example.com")
    monkeypatch.setattr(photos, "MAX_BYTES", 1000)
    response = upload(client, token, image_bytes(size=(600, 600)))
    assert response.status_code == 413


def test_gallery_limit_order_and_delete(client, media_root):
    token = register(client, "alice@example.com")
    ids = []
    for i in range(photos.GALLERY_LIMIT):
        reset_limits(client)
        response = upload(client, token, image_bytes(color=(i * 40, 10, 10)))
        assert response.status_code == 201
        ids.append(response.json()["id"])
    extra = upload(client, token, image_bytes())
    assert extra.status_code == 409 and extra.json()["code"] == "photo_limit"
    assert len(list(media_root.rglob("*.webp"))) == 10, "a rejected upload leaves no files behind"

    reordered = client.put("/api/me/photos/order", headers=auth(token), json={"ids": ids[::-1]}).json()
    assert [p["id"] for p in reordered["gallery"]] == ids[::-1]
    assert [p["position"] for p in reordered["gallery"]] == list(range(5))
    assert client.put("/api/me/photos/order", headers=auth(token), json={"ids": ids[:4]}).status_code == 422
    assert client.put("/api/me/photos/order", headers=auth(token), json={"ids": [ids[0]] * 5}).status_code == 422

    assert client.delete(f"/api/me/photos/{ids[2]}", headers=auth(token)).status_code == 204
    left = client.get("/api/me/photos", headers=auth(token)).json()["gallery"]
    assert [p["position"] for p in left] == [0, 1, 2, 3] and ids[2] not in [p["id"] for p in left]
    assert len(list(media_root.rglob("*.webp"))) == 8


def test_database_enforces_the_slot_rules(client):
    token = register(client, "alice@example.com")
    upload(client, token, image_bytes(), kind="avatar")
    user_id = client.get("/api/me", headers=auth(token)).json()["id"]
    base = {"user_id": user_id, "width": 10, "height": 10, "byte_size": 10, "created_at": utc_now()}
    with client.session_factory() as db:
        for values in ({"kind": "avatar", "position": 0}, {"kind": "gallery", "position": 5}, {"kind": "avatar", "position": 1}):
            with pytest.raises(IntegrityError):
                db.execute(insert(profile_photos).values(**base, **values, storage_key=media_storage.new_key()))
                db.flush()
            db.rollback()


def test_new_avatar_replaces_the_old_one_and_its_files(client, media_root):
    token = register(client, "alice@example.com")
    first = upload(client, token, image_bytes(color=(1, 2, 3)), kind="avatar").json()
    old_files = set(media_root.rglob("*.webp"))
    old_etag = client.get(first["url"], headers=auth(token)).headers["etag"]
    second = upload(client, token, image_bytes(color=(9, 8, 7)), kind="avatar").json()
    assert client.get("/api/me/photos", headers=auth(token)).json()["avatar"]["id"] == second["id"]
    # SQLite may reuse the row id; the storage key (ETag) is new, so cached copies revalidate.
    assert client.get(second["url"], headers=auth(token)).headers["etag"] != old_etag
    assert not old_files & set(media_root.rglob("*.webp")) and len(list(media_root.rglob("*.webp"))) == 2


def test_photo_access_follows_profile_privacy_and_blocks(client):
    alice = register(client, "alice@example.com", "Аліса")
    bob = register(client, "bob@example.com", "Боб")
    avatar = upload(client, alice, image_bytes(), kind="avatar").json()
    gallery = upload(client, alice, image_bytes()).json()
    alice_id = client.get("/api/me", headers=auth(alice)).json()["id"]
    bob_id = client.get("/api/me", headers=auth(bob)).json()["id"]

    assert client.get(avatar["url"], headers=auth(bob)).status_code == 404, "unfinished profiles are invisible"
    complete_profile(client, alice, "Аліса", show_photos=False)
    assert client.get(avatar["url"], headers=auth(bob)).status_code == 200, "the avatar belongs to the visible card"
    assert client.get(gallery["url"], headers=auth(bob)).status_code == 404, "gallery hidden until show_photos"
    assert client.get(f"/api/users/{alice_id}/photos", headers=auth(bob)).json()["gallery"] == []

    complete_profile(client, alice, "Аліса", show_photos=True)
    assert client.get(gallery["url"], headers=auth(bob)).status_code == 200
    assert len(client.get(f"/api/users/{alice_id}/photos", headers=auth(bob)).json()["gallery"]) == 1

    assert client.put(f"/api/me/blocks/{bob_id}", headers=auth(alice)).status_code == 204
    assert client.get(avatar["url"], headers=auth(bob)).status_code == 404
    assert client.get(gallery["url"], headers=auth(bob)).status_code == 404
    assert client.get(f"/api/users/{alice_id}/photos", headers=auth(bob)).status_code == 404
    assert client.get(avatar["url"]).status_code == 401, "anonymous visitors never see photos"
    assert client.delete(f"/api/me/photos/{avatar['id']}", headers=auth(bob)).status_code == 404, "no IDOR"
    assert client.get(avatar["url"], headers=auth(alice)).status_code == 200, "the owner always sees own photos"


def test_storage_paths_cannot_escape_the_media_root():
    for key in ("../../etc/passwd", "..", "A" * 32, "0" * 31, "0" * 32 + "/x"):
        with pytest.raises(ValueError):
            media_storage.storage._path(key, "full")
    with pytest.raises(ValueError):
        media_storage.storage._path("0" * 32, "../full")


def test_uploads_need_csrf_and_are_rate_limited(client):
    token = register(client, "alice@example.com")
    client.cookies.set(security.SESSION_COOKIE, token)
    hostile = client.post("/api/me/photos", content=image_bytes(),
                          headers={"Content-Type": "image/jpeg", "Origin": "https://evil.example"})
    assert hostile.status_code == 403
    client.cookies.delete(security.SESSION_COOKIE)
    user_id = client.get("/api/me", headers=auth(token)).json()["id"]
    with client.session_factory() as db:
        for _ in range(security.RULES["photo_upload_hour"].limit):
            security.hit(db, "photo_upload_hour", str(user_id))
    assert upload(client, token, image_bytes()).status_code == 429
    with client.session_factory() as db:
        assert db.scalar(select(profile_photos.c.id)) is None
