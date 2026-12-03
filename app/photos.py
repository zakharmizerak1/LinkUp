"""Фотографії профілю (FR-014, Q03): аватар і до 5 додаткових фото.

Обробка. Тіло запиту — сирі байти зображення (без multipart), обмежені `LINKUP_PHOTO_MAX_BYTES`
(8 MiB) ще під час читання потоку. Формат визначає Pillow за вмістом, а не за назвою чи Content-Type:
дозволені JPEG, PNG і WebP, без анімації. Розмір перевіряється до декодування (захист від
decompression bomb), потім зображення повертається за EXIF-орієнтацією й перемальовується в нове
RGB-полотно. Зберігаються лише два перекодовані WebP (≤1280 px і мініатюра 320×320) без EXIF, GPS,
ICC та інших метаданих. Оригінал ніде не зберігається.

Цілісність у БД (`profile_photos`). Унікальність (user_id, kind, position) і CHECK на позицію гарантують
не більше одного аватара й п'яти фото галереї навіть за паралельних запитів; запис іде під блокуванням
рядка власника. Файл пишеться до транзакції й видаляється, якщо транзакція не вдалася; старі файли
видаляються лише після успішного commit.

Доступ. Кожне читання зображення перевіряє права: власник; або людина, якій профіль видимий
(завершена анкета, немає блокування в жодному напрямку). Аватар — частина картки профілю;
галерея — лише якщо власник увімкнув `show_photos`.
"""
from __future__ import annotations

import os
import threading
import warnings
from io import BytesIO
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request, Response
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, insert, select, true
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import security
from .api_errors import ApiError
from .database import get_db, utc_isoformat, utc_now
from .media_storage import new_key, storage
from .models import profile_photos, user_profiles
from .social import _lock_users
from .social_visibility import visible_profile_ids

MAX_BYTES = int(os.getenv("LINKUP_PHOTO_MAX_BYTES", str(8 * 1024 * 1024)))
GALLERY_LIMIT = 5
MIN_SIDE = 200
MAX_SIDE = 8000
MAX_PIXELS = 40_000_000
FULL_SIDE = 1280
THUMB_SIDE = 320
FORMATS = {"JPEG", "PNG", "WEBP"}
Image.MAX_IMAGE_PIXELS = MAX_PIXELS
_decoders = threading.BoundedSemaphore(int(os.getenv("LINKUP_PHOTO_CONCURRENCY", "2")))

Id = Annotated[int, Field(gt=0, le=2147483647)]


class PhotoRejected(ApiError):
    def __init__(self, detail: str, status: int = 422):
        super().__init__(status, "photo_rejected", detail)


def _encode(image: Image.Image) -> bytes:
    out = BytesIO()
    image.save(out, "WEBP", quality=82, method=4)
    return out.getvalue()


def process_image(raw: bytes) -> tuple[bytes, bytes, int, int]:
    """Перевіряє та перекодовує зображення. Повертає (full, thumb, ширина, висота)."""
    if not raw:
        raise PhotoRejected("Файл порожній.")
    with _decoders, warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        try:
            with Image.open(BytesIO(raw)) as source:
                if source.format not in FORMATS:
                    raise PhotoRejected("Підтримуються лише JPEG, PNG і WebP.", 415)
                width, height = source.size
                if min(width, height) < MIN_SIDE:
                    raise PhotoRejected(f"Зображення замале: потрібно щонайменше {MIN_SIDE}×{MIN_SIDE} px.")
                if max(width, height) > MAX_SIDE or width * height > MAX_PIXELS:
                    raise PhotoRejected(f"Зображення завелике: до {MAX_SIDE} px по стороні й {MAX_PIXELS // 1_000_000} Мп.")
                if getattr(source, "n_frames", 1) > 1:
                    raise PhotoRejected("Анімовані зображення не підтримуються.")
                source.load()
                oriented = ImageOps.exif_transpose(source)
                rgba = oriented.convert("RGBA")
        except PhotoRejected:
            raise
        except (UnidentifiedImageError, Image.DecompressionBombError, Image.DecompressionBombWarning, OSError, ValueError, SyntaxError):
            raise PhotoRejected("Не вдалося прочитати зображення. Обери інший файл JPEG, PNG або WebP.", 415)
        # Нове полотно без жодних метаданих оригіналу (EXIF, GPS, ICC, XMP, коментарі).
        clean = Image.new("RGB", rgba.size, (255, 255, 255))
        clean.paste(rgba, mask=rgba.getchannel("A"))
        full = clean.copy()
        full.thumbnail((FULL_SIDE, FULL_SIDE), Image.Resampling.LANCZOS)
        thumb = ImageOps.fit(clean, (THUMB_SIDE, THUMB_SIDE), Image.Resampling.LANCZOS)
        return _encode(full), _encode(thumb), full.width, full.height


async def capped_body(request: Request) -> bytes:
    """Читає тіло потоком і обриває його після MAX_BYTES (не довіряє Content-Length)."""
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > MAX_BYTES:
        raise PhotoRejected(f"Файл завеликий: максимум {MAX_BYTES // (1024 * 1024)} МБ.", 413)
    chunks, size = [], 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > MAX_BYTES:
            raise PhotoRejected(f"Файл завеликий: максимум {MAX_BYTES // (1024 * 1024)} МБ.", 413)
        chunks.append(chunk)
    return b"".join(chunks)


def photo_dict(row) -> dict:
    return {"id": row["id"], "kind": row["kind"], "position": row["position"],
            "width": row["width"], "height": row["height"], "created_at": utc_isoformat(row["created_at"]),
            "url": f"/api/photos/{row['id']}", "thumb_url": f"/api/photos/{row['id']}?size=thumb"}


def _rows(db: Session, user_id: int, *, gallery: bool = True):
    p = profile_photos.c
    stmt = select(profile_photos).where(p.user_id == user_id)
    if not gallery:
        stmt = stmt.where(p.kind == "avatar")
    return db.execute(stmt.order_by(p.kind, p.position)).mappings().all()


def photo_set(db: Session, user_id: int, *, gallery: bool = True) -> dict:
    rows = _rows(db, user_id, gallery=gallery)
    avatar = next((photo_dict(r) for r in rows if r["kind"] == "avatar"), None)
    return {"avatar": avatar, "gallery": [photo_dict(r) for r in rows if r["kind"] == "gallery"],
            "limit": GALLERY_LIMIT}


def _store(raw: bytes) -> tuple[str, dict]:
    full, thumb, width, height = process_image(raw)
    key = new_key()
    storage.save(key, "full", full)
    storage.save(key, "thumb", thumb)
    return key, {"width": width, "height": height, "byte_size": len(full)}


class OrderIn(BaseModel):
    ids: list[Id] = Field(max_length=GALLERY_LIMIT)


def photos_router(authenticated) -> APIRouter:
    router = APIRouter(prefix="/api", tags=["photos"])
    auth = Depends(authenticated)
    database = Depends(get_db)

    @router.get("/me/photos")
    def my_photos(user=auth, db: Session = database):
        return photo_set(db, user.id)

    def _insert(db: Session, user_id: int, kind: str, raw: bytes) -> dict:
        security.enforce(db, "photo_upload_hour", str(user_id))
        key, meta = _store(raw)  # до блокування: декодування повільне
        replaced = None
        try:
            _lock_users(db, user_id)
            p = profile_photos.c
            if kind == "avatar":
                replaced = db.scalar(select(p.storage_key).where(p.user_id == user_id, p.kind == "avatar"))
                db.execute(delete(profile_photos).where(p.user_id == user_id, p.kind == "avatar"))
                position = 0
            else:
                position = db.scalar(select(func.count()).where(p.user_id == user_id, p.kind == "gallery"))
                if position >= GALLERY_LIMIT:
                    raise ApiError(409, "photo_limit", f"Можна додати не більше {GALLERY_LIMIT} фото. Видали одне, щоб додати нове.")
            photo_id = db.execute(insert(profile_photos).values(
                user_id=user_id, kind=kind, position=position, storage_key=key, created_at=utc_now(), **meta,
            ).returning(p.id)).scalar_one()
            db.commit()
        except BaseException as error:
            db.rollback()
            storage.delete(key)
            if isinstance(error, IntegrityError):
                raise ApiError(409, "photo_conflict", "Фото змінилися в іншій вкладці. Онови сторінку й спробуй ще раз.")
            raise
        if replaced:
            storage.delete(replaced)
        row = db.execute(select(profile_photos).where(profile_photos.c.id == photo_id)).mappings().one()
        return photo_dict(row)

    @router.post("/me/photos/avatar", status_code=201)
    def upload_avatar(raw: bytes = Depends(capped_body), user=auth, db: Session = database):
        return _insert(db, user.id, "avatar", raw)

    @router.post("/me/photos", status_code=201)
    def upload_photo(raw: bytes = Depends(capped_body), user=auth, db: Session = database):
        return _insert(db, user.id, "gallery", raw)

    def _rewrite_gallery(db: Session, user_id: int, rows) -> None:
        """Перезаписує галерею з позиціями 0..n-1 в одній транзакції (без тимчасових порушень UNIQUE)."""
        p = profile_photos.c
        db.execute(delete(profile_photos).where(p.user_id == user_id, p.kind == "gallery"))
        for position, row in enumerate(rows):
            db.execute(insert(profile_photos).values({**dict(row), "position": position}))

    @router.delete("/me/photos/{photo_id}", status_code=204)
    def delete_photo(photo_id: Id, user=auth, db: Session = database):
        _lock_users(db, user.id)
        rows = _rows(db, user.id)
        target = next((r for r in rows if r["id"] == photo_id), None)
        if target is None:
            raise ApiError(404, "not_found", "Фото не знайдено")
        if target["kind"] == "avatar":
            db.execute(delete(profile_photos).where(profile_photos.c.id == photo_id))
        else:
            _rewrite_gallery(db, user.id, [r for r in rows if r["kind"] == "gallery" and r["id"] != photo_id])
        db.commit()
        storage.delete(target["storage_key"])
        return Response(status_code=204)

    @router.put("/me/photos/order")
    def reorder(data: OrderIn, user=auth, db: Session = database):
        _lock_users(db, user.id)
        gallery = [r for r in _rows(db, user.id) if r["kind"] == "gallery"]
        by_id = {r["id"]: r for r in gallery}
        if len(data.ids) != len(set(data.ids)) or set(data.ids) != set(by_id):
            raise ApiError(422, "validation_error", "Передай усі фото галереї рівно по одному разу.", {"ids": "Некоректний порядок"})
        _rewrite_gallery(db, user.id, [by_id[i] for i in data.ids])
        db.commit()
        return photo_set(db, user.id)

    @router.get("/users/{user_id}/photos")
    def user_photos(user_id: Id, user=auth, db: Session = database):
        if user_id == user.id:
            return photo_set(db, user.id)
        if db.scalar(select(1).where(user_profiles.c.user_id.in_(visible_profile_ids(user.id)),
                                     user_profiles.c.user_id == user_id)) is None:
            raise ApiError(404, "not_found", "Профіль не знайдено")
        shows = db.scalar(select(user_profiles.c.show_photos).where(user_profiles.c.user_id == user_id))
        return photo_set(db, user_id, gallery=bool(shows))

    @router.get("/photos/{photo_id}")
    def photo_file(photo_id: Id, request: Request, size: Literal["full", "thumb"] = Query(default="full"),
                   user=auth, db: Session = database):
        p, prof = profile_photos.c, user_profiles.c
        row = db.execute(select(p.user_id, p.kind, p.storage_key).where(p.id == photo_id)).mappings().one_or_none()
        allowed = row is not None and (row["user_id"] == user.id or db.scalar(
            select(1).where(prof.user_id == row["user_id"], prof.user_id.in_(visible_profile_ids(user.id)),
                            true() if row["kind"] == "avatar" else prof.show_photos.is_(True))) is not None)
        if not allowed:
            raise ApiError(404, "not_found", "Фото не знайдено")
        etag = f'"{row["storage_key"]}-{size}"'
        headers = {"Cache-Control": "private, no-cache", "ETag": etag,
                   "Content-Disposition": 'inline; filename="photo.webp"',
                   "Content-Security-Policy": "default-src 'none'; sandbox"}
        if request.headers.get("if-none-match") == etag:
            return Response(status_code=304, headers=headers)
        data = storage.read(row["storage_key"], size)
        if data is None:
            raise ApiError(404, "not_found", "Фото не знайдено")
        return Response(content=data, media_type="image/webp", headers=headers)

    return router
