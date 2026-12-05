"""Мій профіль: дані, інтереси, пароль і аватар."""

import io
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import delete, insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import config
from ..db import get_db
from ..models import User, user_interests
from ..schemas import PasswordIn, ProfileIn, age
from ..security import current_user, end_all_sessions, hash_password, start_session, verify_password

router = APIRouter(prefix="/api/me", tags=["Мій профіль"])

# Pillow сам відмовиться відкривати надто великі зображення («бомби»).
Image.MAX_IMAGE_PIXELS = config.AVATAR_MAX_PIXELS


def interest_ids(db: Session, user_id: int) -> list[int]:
    return list(db.scalars(
        select(user_interests.c.interest_id).where(user_interests.c.user_id == user_id)
    ))


def private_profile(db: Session, user: User) -> dict:
    """Усе про мене. Цю відповідь бачить лише сам власник."""
    return {
        "id": user.id,
        "email": user.email,
        "name": user.name,
        "birth_date": user.birth_date.isoformat(),
        "age": age(user.birth_date),
        "district_id": user.district_id,
        "bio": user.bio,
        "interest_ids": interest_ids(db, user.id),
        "has_avatar": user.avatar_file is not None,
        "role": user.role,
    }


@router.get("")
def read_me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return private_profile(db, user)


@router.put("")
def update_me(data: ProfileIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    user.name = data.name
    user.birth_date = data.birth_date
    user.district_id = data.district_id
    user.bio = data.bio
    try:
        # Інтереси замінюємо повністю: видаляємо старі зв'язки й додаємо нові.
        db.execute(delete(user_interests).where(user_interests.c.user_id == user.id))
        for interest_id in set(data.interest_ids):
            db.execute(insert(user_interests).values(user_id=user.id, interest_id=interest_id))
        db.commit()
    except IntegrityError:
        # Зовнішній ключ не пропустив неіснуючий район або інтерес.
        db.rollback()
        raise HTTPException(422, "Невідомий район або інтерес")
    return private_profile(db, user)


@router.put("/password", status_code=204)
def change_password(data: PasswordIn, response: Response,
                    user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not verify_password(data.current_password, user.password_hash):
        raise HTTPException(400, "Поточний пароль неправильний")
    user.password_hash = hash_password(data.new_password)
    # Виходимо з усіх інших пристроїв і відкриваємо нову сесію в цьому браузері.
    end_all_sessions(db, user.id)
    start_session(db, response, user)
    db.commit()


def save_avatar_file(data: bytes) -> str:
    """Перевіряє зображення, зменшує його і зберігає як WebP. Повертає ім'я файлу."""
    try:
        image = Image.open(io.BytesIO(data))
        if image.format not in ("JPEG", "PNG", "WEBP"):
            raise HTTPException(422, "Підтримуються лише JPEG, PNG і WebP")
        image.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise HTTPException(422, "Файл не є коректним зображенням")
    # Перекодування прибирає метадані (EXIF з GPS) і будь-який вбудований вміст.
    image = ImageOps.exif_transpose(image).convert("RGB")
    image.thumbnail((config.AVATAR_SIZE, config.AVATAR_SIZE))
    name = f"{secrets.token_hex(16)}.webp"
    config.MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    image.save(config.MEDIA_DIR / name, "WEBP", quality=85)
    return name


def delete_avatar_file(name: str | None) -> None:
    if name:
        (config.MEDIA_DIR / name).unlink(missing_ok=True)


@router.post("/avatar")
async def upload_avatar(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    data = await request.body()
    if not data:
        raise HTTPException(422, "Обери файл зображення")
    if len(data) > config.AVATAR_MAX_BYTES:
        raise HTTPException(413, "Файл більший за 5 МБ")
    old_file = user.avatar_file
    user.avatar_file = save_avatar_file(data)
    db.commit()
    delete_avatar_file(old_file)
    return private_profile(db, user)


@router.delete("/avatar")
def remove_avatar(user: User = Depends(current_user), db: Session = Depends(get_db)):
    old_file = user.avatar_file
    user.avatar_file = None
    db.commit()
    delete_avatar_file(old_file)
    return private_profile(db, user)
