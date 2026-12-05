"""Реєстрація, вхід і вихід."""

import hmac

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import User
from ..schemas import LoginIn, RegisterIn
from .. import config
from ..security import (DUMMY_HASH, clear_failures, end_session, find_session, hash_password, lock_login_keys,
                        login_keys, record_failure, start_session, too_many_failures, verify_password)
from .profile import private_profile

router = APIRouter(prefix="/api/auth", tags=["Вхід"])


@router.get("/session")
def read_session(request: Request, db: Session = Depends(get_db)):
    """Чи увійшов користувач. Гість отримує user: null, а не помилку 401."""
    session = find_session(db, request)
    user = db.get(User, session.user_id) if session else None
    if user is None or user.is_blocked:
        return {"user": None, "csrf_token": None}
    return {"user": private_profile(db, user), "csrf_token": session.csrf_token}


@router.get("/registration")
def registration_mode():
    """Чи потрібен код запрошення (демонстраційна версія на хостингу)."""
    return {"invite_required": bool(config.INVITE_CODE)}


@router.post("/register", status_code=201)
def register(data: RegisterIn, response: Response, db: Session = Depends(get_db)):
    if config.INVITE_CODE and not hmac.compare_digest(data.invite_code.encode(), config.INVITE_CODE.encode()):
        raise HTTPException(403, "Неправильний код запрошення")
    user = User(
        email=data.email.lower(),
        password_hash=hash_password(data.password),
        name=data.name,
        birth_date=data.birth_date,
        district_id=data.district_id,
    )
    db.add(user)
    try:
        db.flush()  # тут спрацює UNIQUE(email) або зовнішній ключ району
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Обліковий запис з таким email уже існує або район невідомий")
    session = start_session(db, response, user)
    db.commit()
    return {"user": private_profile(db, user), "csrf_token": session.csrf_token}


@router.post("/login")
def login(data: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    email = data.email.lower()
    keys = login_keys(email, request)
    lock_login_keys(db, keys)  # спроби з тим самим email — по черзі (див. security.py)
    if too_many_failures(db, keys):
        raise HTTPException(429, "Забагато спроб входу. Спробуй через 15 хвилин.")

    user = db.scalar(select(User).where(User.email == email))
    # Пароль перевіряємо навіть для неіснуючого email, щоб час відповіді був однаковим.
    password_ok = verify_password(data.password, user.password_hash if user else DUMMY_HASH)
    if user is None or not password_ok:
        record_failure(db, keys)
        db.commit()
        raise HTTPException(401, "Неправильний email або пароль")
    if user.is_blocked:
        raise HTTPException(403, "Обліковий запис заблоковано адміністратором")

    clear_failures(db, keys)
    session = start_session(db, response, user)
    db.commit()
    return {"user": private_profile(db, user), "csrf_token": session.csrf_token}


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    end_session(db, request, response)
    db.commit()
