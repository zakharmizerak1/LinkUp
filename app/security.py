"""Безпека: паролі, сесії, CSRF, обмеження спроб входу і перевірка прав доступу."""

import hashlib
import hmac
import secrets
from datetime import datetime, timezone

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from . import config
from .db import get_db
from .models import LoginAttempt, User, UserSession

# ---------------------------------------------------------------- Паролі (Argon2id)

password_hasher = PasswordHasher()
# Хеш випадкового пароля для входу з неіснуючим email: перевірка займає стільки ж часу,
# тож за часом відповіді не можна дізнатися, чи зареєстрована адреса.
DUMMY_HASH = password_hasher.hash(secrets.token_urlsafe(16))


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return password_hasher.verify(password_hash, password)
    except VerificationError:
        return False


# ---------------------------------------------------------------- Сесії

def now() -> datetime:
    return datetime.now(timezone.utc)


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def start_session(db: Session, response: Response, user: User) -> UserSession:
    """Створює нову сесію і ставить cookie. У БД потрапляє лише хеш токена."""
    token = secrets.token_urlsafe(32)
    session = UserSession(
        token_hash=sha256(token),
        user_id=user.id,
        csrf_token=secrets.token_urlsafe(32),
        expires_at=now() + config.SESSION_LIFETIME,
    )
    db.add(session)
    response.set_cookie(
        config.SESSION_COOKIE, token,
        max_age=int(config.SESSION_LIFETIME.total_seconds()),
        httponly=True,        # JavaScript не бачить cookie: XSS не зможе її вкрасти
        samesite="lax",       # браузер не надсилає cookie з POST-запитами з чужих сайтів
        secure=config.COOKIE_SECURE,
        path="/",
    )
    return session


def end_session(db: Session, request: Request, response: Response) -> None:
    token = request.cookies.get(config.SESSION_COOKIE)
    if token:
        db.execute(delete(UserSession).where(UserSession.token_hash == sha256(token)))
    response.delete_cookie(config.SESSION_COOKIE, path="/")


def end_all_sessions(db: Session, user_id: int) -> None:
    """Виходить з усіх пристроїв: після зміни пароля або блокування."""
    db.execute(delete(UserSession).where(UserSession.user_id == user_id))


def find_session(db: Session, request: Request) -> UserSession | None:
    token = request.cookies.get(config.SESSION_COOKIE)
    if not token or len(token) > 100:
        return None
    return db.scalar(select(UserSession).where(
        UserSession.token_hash == sha256(token),
        UserSession.expires_at > now(),
    ))


# ---------------------------------------------------------------- Залежності для роутерів

def optional_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    """Поточний користувач або None для гостя. Для змінних запитів перевіряє CSRF-токен."""
    session = find_session(db, request)
    if session is None:
        return None
    user = db.get(User, session.user_id)
    if user is None or user.is_blocked:
        return None
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        sent = request.headers.get("X-CSRF-Token", "")
        if not hmac.compare_digest(sent, session.csrf_token):
            raise HTTPException(403, "Запит відхилено захистом від CSRF. Онови сторінку.")
    return user


def current_user(user: User | None = Depends(optional_user)) -> User:
    if user is None:
        raise HTTPException(401, "Потрібно увійти")
    return user


def admin_user(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Лише для адміністратора")
    return user


# ---------------------------------------------------------------- Перевірка джерела запиту

def same_origin(request: Request) -> bool:
    """Запит, що змінює дані, має прийти з нашого ж сайту (заголовок Origin або Referer)."""
    source = request.headers.get("origin") or request.headers.get("referer") or ""
    own = f"{request.url.scheme}://{request.url.netloc}"
    return source == own or source.startswith(own + "/")


# ---------------------------------------------------------------- Обмеження спроб входу

def login_key(email: str, request: Request) -> str:
    ip = request.client.host if request.client else "unknown"
    return sha256(f"{email}|{ip}")


def lock_login_key(db: Session, key: str) -> None:
    """Транзакційне advisory-блокування для пари email + IP.

    Без нього десять одночасних запитів могли б усі порахувати «4 невдачі» до того, як хтось
    із них запише п'яту, і кожен отримав би ще одну спробу. З блокуванням запити з тим самим
    ключем виконуються по черзі: перевірка ліміту і запис невдачі стають однією атомарною дією.
    Блокування знімається автоматично під час COMMIT або ROLLBACK.
    """
    db.execute(select(func.pg_advisory_xact_lock(func.hashtext(key))))


def too_many_failures(db: Session, key: str) -> bool:
    since = now() - config.LOGIN_WINDOW
    failures = db.scalar(select(func.count()).select_from(LoginAttempt).where(
        LoginAttempt.key_hash == key, LoginAttempt.attempted_at > since,
    ))
    return failures >= config.LOGIN_MAX_FAILURES


def record_failure(db: Session, key: str) -> None:
    db.add(LoginAttempt(key_hash=key))
    # Старі записи більше не потрібні.
    db.execute(delete(LoginAttempt).where(LoginAttempt.attempted_at < now() - config.LOGIN_WINDOW))


def clear_failures(db: Session, key: str) -> None:
    db.execute(delete(LoginAttempt).where(LoginAttempt.key_hash == key))
