"""Підтвердження email і відновлення пароля (FR-004, FR-006, Q02, SEC-007).

Токени
    `secrets.token_urlsafe(32)` (256 біт). У БД (`account_tokens`) лише SHA-256: витік таблиці не дає
    робочих посилань, а повільний хеш не потрібен, бо токен не вгадується перебором. Кожен токен має вид
    (`verify` | `reset`), строк дії та `consumed_at`. Використання — один атомарний UPDATE … RETURNING з
    умовами «не використаний і не прострочений»: з двох одночасних запитів з тим самим токеном успішний
    лише один. Новий токен того самого виду анулює попередні невикористані.

Нейтральні відповіді
    Реєстрація, повторне надсилання листа й запит відновлення завжди відповідають 202 з однаковим тілом,
    незалежно від того, чи існує адреса. Різниця видна лише власнику скриньки з листа. Обмеження частоти:
    за IP — відкрите (429), за адресою — тихе (лист просто не надсилається), щоб не можна було засипати
    чужу скриньку і щоб 429 не розкривав існування акаунта.

Посилання
    `/verify-email#token=…`, `/reset-password#token=…`: токен у фрагменті не надсилається на сервер під час
    завантаження сторінки й не потрапляє в журнали доступу чи заголовок Referer.
"""
from __future__ import annotations

import secrets
from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from . import mailer, security
from .api_errors import ApiError
from .database import get_db, utc_now
from .models import User, account_tokens
from .passwords import hash_password

VERIFY_TTL = timedelta(hours=24)
RESET_TTL = timedelta(minutes=30)

NEUTRAL = {
    "status": "accepted",
    "detail": "Якщо адресу можна використати, ми надіслали на неї лист. Перевір пошту, зокрема папку «Спам».",
}
INVALID_LINK = "Посилання недійсне, уже використане або прострочене. Запроси новий лист."


def issue_token(db: Session, user_id: int, kind: str) -> str:
    """Новий одноразовий токен; попередні невикористані токени цього виду анулюються."""
    now = utc_now()
    db.execute(update(account_tokens)
               .where(account_tokens.c.user_id == user_id, account_tokens.c.kind == kind,
                      account_tokens.c.consumed_at.is_(None))
               .values(consumed_at=now))
    db.execute(delete(account_tokens).where(account_tokens.c.expires_at < now - timedelta(days=7)))
    token = secrets.token_urlsafe(32)
    db.execute(account_tokens.insert().values(
        user_id=user_id, kind=kind, token_digest=security.token_digest(token),
        issued_at=now, expires_at=now + (VERIFY_TTL if kind == "verify" else RESET_TTL)))
    return token


def consume_token(db: Session, token: str, kind: str) -> int | None:
    """Атомарно позначає токен використаним і повертає ID власника; None — недійсний."""
    if not token or len(token) > 128:
        return None
    now = utc_now()
    return db.execute(
        update(account_tokens)
        .where(account_tokens.c.token_digest == security.token_digest(token), account_tokens.c.kind == kind,
               account_tokens.c.consumed_at.is_(None), account_tokens.c.expires_at > now)
        .values(consumed_at=now)
        .returning(account_tokens.c.user_id)
    ).scalar_one_or_none()


def revoke_tokens(db: Session, user_id: int) -> None:
    db.execute(update(account_tokens)
               .where(account_tokens.c.user_id == user_id, account_tokens.c.consumed_at.is_(None))
               .values(consumed_at=utc_now()))


def _mail_allowed(db: Session, email: str) -> bool:
    """Тихий ліміт листів на одну адресу: захищає чужу скриньку від спаму через наші форми."""
    hits, _ = security.hit(db, "mail_email", email)
    return hits <= security.RULES["mail_email"].limit


def _link(request: Request, path: str, token: str) -> str:
    return f"{mailer.public_url(str(request.base_url))}{path}#token={token}"


def send_verification(db: Session, background: BackgroundTasks, request: Request, user: User) -> None:
    if not _mail_allowed(db, user.email):
        return
    token = issue_token(db, user.id, "verify")
    db.commit()
    hours = int(VERIFY_TTL.total_seconds() // 3600)
    background.add_task(mailer.deliver, mailer.verification_mail(user.email, user.name, _link(request, "/verify-email", token), hours))


def send_account_exists(db: Session, background: BackgroundTasks, request: Request, user: User) -> None:
    """Повторна реєстрація: пароль наявного акаунта не змінюється. Власник отримує посилання для
    встановлення пароля (для непідтвердженої адреси воно ж і підтверджує її). Так той, хто першим
    зареєструвався з чужою адресою, не отримає акаунт із власним паролем після кліку справжнього власника."""
    if user.status != "active" or not _mail_allowed(db, user.email):
        return
    token = issue_token(db, user.id, "reset")
    db.commit()
    minutes = int(RESET_TTL.total_seconds() // 60)
    background.add_task(mailer.deliver, mailer.account_exists_mail(
        user.email, user.name, _link(request, "/reset-password", token), minutes, user.email_verified_at is not None))


class EmailIn(BaseModel):
    email: str = Field(min_length=3, max_length=255)

    @field_validator("email")
    @classmethod
    def normalize(cls, value: str) -> str:
        return value.strip().lower()


class TokenIn(BaseModel):
    token: str = Field(min_length=16, max_length=128)


class ResetIn(TokenIn):
    new_password: str = Field(min_length=10, max_length=128)


def _user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == email))


router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/verification", status_code=202)
def resend_verification(data: EmailIn, request: Request, background: BackgroundTasks, db: Session = Depends(get_db)):
    security.enforce(db, "recovery_ip", security.client_ip(request))
    user = _user_by_email(db, data.email)
    if user is not None and user.status == "active" and user.email_verified_at is None:
        send_verification(db, background, request, user)
    return NEUTRAL


@router.post("/verify-email")
def verify_email(data: TokenIn, request: Request, db: Session = Depends(get_db)):
    security.enforce(db, "token_ip", security.client_ip(request))
    user_id = consume_token(db, data.token, "verify")
    if user_id is None:
        db.rollback()
        raise ApiError(400, "invalid_token", INVALID_LINK)
    db.execute(update(User).where(User.id == user_id, User.email_verified_at.is_(None))
               .values(email_verified_at=utc_now()))
    db.commit()
    return {"status": "verified", "detail": "Email підтверджено. Тепер можна увійти."}


@router.post("/password-reset", status_code=202)
def request_password_reset(data: EmailIn, request: Request, background: BackgroundTasks, db: Session = Depends(get_db)):
    security.enforce(db, "recovery_ip", security.client_ip(request))
    user = _user_by_email(db, data.email)
    if user is not None and user.status == "active" and _mail_allowed(db, user.email):
        token = issue_token(db, user.id, "reset")
        db.commit()
        minutes = int(RESET_TTL.total_seconds() // 60)
        background.add_task(mailer.deliver, mailer.reset_mail(user.email, user.name, _link(request, "/reset-password", token), minutes))
    return NEUTRAL


@router.post("/password-reset/confirm")
def confirm_password_reset(data: ResetIn, request: Request, background: BackgroundTasks, db: Session = Depends(get_db)):
    security.enforce(db, "token_ip", security.client_ip(request))
    new_hash = hash_password(data.new_password)  # до транзакції: Argon2 не тримає блокування рядків
    user_id = consume_token(db, data.token, "reset")
    if user_id is None:
        db.rollback()
        raise ApiError(400, "invalid_token", INVALID_LINK)
    user = db.get(User, user_id)
    user.password_hash = new_hash
    user.token_version += 1
    if user.email_verified_at is None:
        user.email_verified_at = utc_now()  # посилання з листа доводить володіння адресою
    # Одна транзакція: токен використано, пароль змінено, усі сесії й інші посилання відкликано.
    security.revoke_user_sessions(db, user.id)
    revoke_tokens(db, user.id)
    db.commit()
    background.add_task(mailer.deliver, mailer.password_changed_mail(user.email, user.name))
    return {"status": "password_reset", "detail": "Пароль змінено, усі сесії завершено. Увійди з новим паролем."}
