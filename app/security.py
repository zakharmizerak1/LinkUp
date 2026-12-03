"""Server-side sessions, CSRF protection and shared rate limits (SEC-003, SEC-009, SEC-010).

Sessions
    Opaque `secrets.token_urlsafe(32)` tokens. The database keeps only SHA-256 digests in the
    existing `sessions` table. `expires_at` slides with activity (idle timeout) but never past
    `issued_at + absolute lifetime`. Browsers receive the token only as an HttpOnly cookie;
    non-browser API clients may send the same opaque token as `Authorization: Bearer`.

CSRF
    Every unsafe `/api/` request that is not Bearer-authenticated must carry an `Origin`
    (or, failing that, `Referer`) equal to an allowed origin, plus an `X-CSRF-Token` header equal to
    the CSRF cookie. The token is HMAC-bound to the current session (or to "anonymous" before login),
    so a token issued for one session is useless for another. SameSite=Lax is defence in depth only.

Rate limits
    Fixed-window counters in `rate_limit_hits`, updated with one atomic upsert, so the limit is
    shared by every worker process. Keys are HMAC digests: raw IPs and emails are never stored.
    Client IP is the socket peer address; forwarded headers are not read here (uvicorn only
    rewrites the peer from trusted proxies listed in `--forwarded-allow-ips`).
"""
from __future__ import annotations

import hashlib
import hmac
import math
import os
import random
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from urllib.parse import urlsplit

from fastapi import HTTPException, Request, Response
from sqlalchemy import and_, case, delete, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from .database import utc_now
from .models import User, rate_limit_hits, sessions

# Secure by default: anything except an explicit development value is treated as production, so a
# missing, empty or mistyped LINKUP_ENV never relaxes cookies, API docs or secret handling.
ENVIRONMENT = os.getenv("LINKUP_ENV", "").strip().lower()
DEVELOPMENT = ENVIRONMENT in {"dev", "development"}
PRODUCTION = not DEVELOPMENT


def _seconds(name: str, default: int) -> int:
    value = int(os.getenv(name, default))
    if value <= 0:
        raise RuntimeError(f"{name} must be positive")
    return value


SESSION_ABSOLUTE = timedelta(seconds=_seconds("LINKUP_SESSION_ABSOLUTE_SECONDS", 12 * 3600))
SESSION_IDLE = timedelta(seconds=_seconds("LINKUP_SESSION_IDLE_SECONDS", 2 * 3600))
# Sliding expiry is written at most once per this interval to keep reads cheap.
SESSION_TOUCH = timedelta(minutes=5)

# `__Host-` requires Secure. Browsers accept Secure cookies from http://localhost and 127.0.0.1, but
# other plain-HTTP hosts need LINKUP_ENV=development.
SESSION_COOKIE = "__Host-linkup_session" if PRODUCTION else "linkup_session"
CSRF_COOKIE = "__Host-linkup_csrf" if PRODUCTION else "linkup_csrf"
CSRF_HEADER = "X-CSRF-Token"
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def _secret() -> bytes:
    from .main import SECRET  # loaded once at import of app.main

    return SECRET.encode()


def token_digest(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


# --- Sessions --------------------------------------------------------------------------------

@dataclass
class Auth:
    user: User
    session_id: int
    digest: bytes
    via_cookie: bool


def create_session(db: Session, user: User) -> str:
    """Issue a brand-new session (never reuse a client-supplied id: no fixation)."""
    token = secrets.token_urlsafe(32)
    now = utc_now()
    db.execute(sessions.insert().values(
        user_id=user.id, token_digest=token_digest(token), issued_at=now,
        expires_at=min(now + SESSION_IDLE, now + SESSION_ABSOLUTE),
    ))
    return token


def revoke_session(db: Session, digest: bytes) -> None:
    db.execute(update(sessions).where(sessions.c.token_digest == digest, sessions.c.revoked_at.is_(None))
               .values(revoked_at=utc_now()))


def revoke_user_sessions(db: Session, user_id: int, keep_digest: bytes | None = None) -> None:
    condition = and_(sessions.c.user_id == user_id, sessions.c.revoked_at.is_(None))
    if keep_digest is not None:
        condition = and_(condition, sessions.c.token_digest != keep_digest)
    db.execute(update(sessions).where(condition).values(revoked_at=utc_now()))


def presented_token(request: Request) -> tuple[str | None, bool]:
    """Return (token, via_cookie). An Authorization header always wins and never falls back."""
    header = request.headers.get("authorization")
    if header is not None:
        return (header[7:].strip() or None, False) if header.startswith("Bearer ") else (None, False)
    return request.cookies.get(SESSION_COOKIE) or None, True


def resolve_session(request: Request, db: Session) -> Auth | None:
    token, via_cookie = presented_token(request)
    if not token or len(token) > 256:
        return None
    digest = token_digest(token)
    now = utc_now()
    row = db.execute(select(sessions).where(
        sessions.c.token_digest == digest, sessions.c.revoked_at.is_(None), sessions.c.expires_at > now,
    )).mappings().first()
    if row is None:
        return None
    user = db.get(User, row["user_id"])
    if user is None or getattr(user, "status", "active") != "active":
        # Заблокований акаунт (AUTH-12) не автентифікується навіть зі старою сесією.
        return None
    sliding = min(now + SESSION_IDLE, row["issued_at"] + SESSION_ABSOLUTE)
    if sliding - row["expires_at"] > SESSION_TOUCH:
        db.execute(update(sessions).where(sessions.c.id == row["id"]).values(expires_at=sliding))
        db.commit()
    return Auth(user=user, session_id=row["id"], digest=digest, via_cookie=via_cookie)


def _cookie_options() -> dict:
    return {"httponly": True, "samesite": "lax", "secure": PRODUCTION, "path": "/"}


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(SESSION_COOKIE, token, max_age=int(SESSION_ABSOLUTE.total_seconds()), **_cookie_options())


# ---- Довірений пристрій (захист від розподіленого блокування входу власника) ----
# Після успішного входу браузер отримує HttpOnly-cookie з HMAC(секрет, user_id, nonce). Загальний ліміт
# невдалих спроб на email (login_email) не застосовується до браузера з такою cookie для цього акаунта:
# сторонній, хто перебирає паролі з багатьох IP, не може заблокувати власника на його пристрої.
# Ліміти на пару email+IP і на IP діють для всіх, тож перебір паролів лишається обмеженим.
DEVICE_COOKIE = "__Host-linkup_device" if PRODUCTION else "linkup_device"
DEVICE_LIFETIME = timedelta(days=180)


def issue_device_token(user_id: int) -> str:
    nonce = secrets.token_urlsafe(12)
    mac = hmac.new(_secret(), f"device|{user_id}|{nonce}".encode(), hashlib.sha256).hexdigest()
    return f"{user_id}.{nonce}.{mac}"


def trusted_device(request: Request, user_id: int | None) -> bool:
    """Чи пред'явив браузер чинну cookie довіреного пристрою саме для цього акаунта."""
    raw = request.cookies.get(DEVICE_COOKIE)
    if not raw or user_id is None:
        return False
    parts = raw.split(".")
    if len(parts) != 3 or parts[0] != str(user_id):
        return False
    expected = hmac.new(_secret(), f"device|{user_id}|{parts[1]}".encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, parts[2])


def set_device_cookie(response: Response, user_id: int) -> None:
    response.set_cookie(DEVICE_COOKIE, issue_device_token(user_id), max_age=int(DEVICE_LIFETIME.total_seconds()), **_cookie_options())


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, **_cookie_options())


def prune_sessions(db: Session) -> None:
    """Drop rows that can never authenticate again (expired or revoked more than a day ago)."""
    cutoff = utc_now() - timedelta(days=1)
    db.execute(delete(sessions).where((sessions.c.expires_at < cutoff) | (sessions.c.revoked_at < cutoff)))


# --- CSRF ------------------------------------------------------------------------------------

def _csrf_binding(session_token: str | None) -> str:
    return token_digest(session_token).hex() if session_token else "anonymous"


def issue_csrf(session_token: str | None) -> str:
    nonce = secrets.token_urlsafe(18)
    mac = hmac.new(_secret(), f"csrf|{nonce}|{_csrf_binding(session_token)}".encode(), hashlib.sha256).hexdigest()
    return f"{nonce}.{mac}"


def csrf_valid_for(value: str | None, session_token: str | None) -> bool:
    if not value or "." not in value or len(value) > 200:
        return False
    nonce, mac = value.split(".", 1)
    expected = hmac.new(_secret(), f"csrf|{nonce}|{_csrf_binding(session_token)}".encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(mac, expected)


def set_csrf_cookie(response: Response, session_token: str | None) -> str:
    value = issue_csrf(session_token)
    # Readable by same-origin JS on purpose (double submit); useless without the HttpOnly session.
    response.set_cookie(CSRF_COOKIE, value, max_age=int(SESSION_ABSOLUTE.total_seconds()),
                        httponly=False, samesite="lax", secure=PRODUCTION, path="/")
    return value


def allowed_origins(request: Request) -> set[str]:
    configured = os.getenv("LINKUP_ALLOWED_ORIGINS", "")
    origins = {item.strip().rstrip("/").lower() for item in configured.split(",") if item.strip()}
    if not origins:
        # Same origin as the request target. A cross-site page cannot choose the Host its victim sends.
        origins = {f"{request.url.scheme}://{request.url.netloc}".lower()}
    return origins


def _origin_of(url: str) -> str | None:
    parts = urlsplit(url)
    if not parts.scheme or not parts.netloc:
        return None
    return f"{parts.scheme}://{parts.netloc}".lower()


def csrf_failure(request: Request) -> str | None:
    """Return a reason when an unsafe API request fails CSRF checks, otherwise None."""
    if request.method not in UNSAFE_METHODS or not request.url.path.startswith("/api/"):
        return None
    if request.headers.get("authorization", "").startswith("Bearer "):
        return None  # browsers never attach Authorization cross-site without a CORS preflight
    origin = request.headers.get("origin")
    source = origin if origin and origin != "null" else None
    if source is None:
        referer = request.headers.get("referer")
        source = _origin_of(referer) if referer else None
    else:
        source = source.rstrip("/").lower()
    if source is None or source not in allowed_origins(request):
        return "origin"
    header = request.headers.get(CSRF_HEADER)
    cookie = request.cookies.get(CSRF_COOKIE)
    if not header or not cookie or not hmac.compare_digest(header, cookie):
        return "token"
    if not csrf_valid_for(header, request.cookies.get(SESSION_COOKIE)):
        return "token"
    return None


# --- Rate limits -----------------------------------------------------------------------------

@dataclass(frozen=True)
class Rule:
    limit: int
    window: int  # seconds


def _rule(name: str, limit: int, window: int) -> Rule:
    """`LINKUP_RATE_<NAME>=count/seconds` overrides the default, e.g. LINKUP_RATE_LOGIN_PAIR=8/900."""
    raw = os.getenv(f"LINKUP_RATE_{name.upper()}")
    if raw:
        count, seconds = (int(part) for part in raw.split("/", 1))
        if count <= 0 or seconds <= 0:
            raise RuntimeError(f"LINKUP_RATE_{name.upper()} must be positive count/seconds")
        return Rule(count, seconds)
    return Rule(limit, window)


# Starting values and rationale: docs/security/SECURITY_REQUIREMENTS.md, section "Обмеження частоти".
RULES: dict[str, Rule] = {
    "login_pair": _rule("login_pair", 8, 15 * 60),         # failed logins for one email from one IP
    "login_ip": _rule("login_ip", 30, 15 * 60),            # failed logins from one IP, any email
    "login_email": _rule("login_email", 100, 3600),        # failed logins for one email, all IPs
    "register_ip": _rule("register_ip", 5, 3600),
    "recovery_ip": _rule("recovery_ip", 10, 3600),         # reset / resend-verification requests per IP
    "mail_email": _rule("mail_email", 3, 3600),            # account mails to one address (silent limit)
    "token_ip": _rule("token_ip", 30, 3600),               # attempts to use email links per IP
    "photo_upload_hour": _rule("photo_upload_hour", 20, 3600),
    "search_history_minute": _rule("search_history_minute", 30, 60),
    "password_user": _rule("password_user", 5, 3600),      # password change attempts
    "search": _rule("search", 120, 60),                    # catalogue reads per user or IP
    "message_minute": _rule("message_minute", 20, 60),
    "message_day": _rule("message_day", 300, 86400),
    "join_day": _rule("join_day", 20, 86400),
    "decision_hour": _rule("decision_hour", 120, 3600),    # accept/reject/withdraw/leave/remove
    "activity_create_day": _rule("activity_create_day", 5, 86400),
    "activity_update_hour": _rule("activity_update_hour", 60, 3600),
    "profile_update_hour": _rule("profile_update_hour", 30, 3600),
}


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _key_digest(bucket: str, key: str) -> bytes:
    return hmac.new(_secret(), f"rate|{bucket}|{key}".encode(), hashlib.sha256).digest()


def _window_start(rule: Rule, now: datetime) -> tuple[datetime, int]:
    epoch = datetime(1970, 1, 1)
    elapsed = int((now - epoch).total_seconds())
    start = elapsed - elapsed % rule.window
    retry_after = max(1, start + rule.window - elapsed)
    return epoch + timedelta(seconds=start), retry_after


def hit(db: Session, bucket: str, key: str, cost: int = 1) -> tuple[int, int]:
    """Atomically add `cost` to the current window and return (hits, retry_after). Commits."""
    rule = RULES[bucket]
    start, retry_after = _window_start(rule, utc_now())
    insert = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    statement = insert(rate_limit_hits).values(
        bucket=bucket, key_digest=_key_digest(bucket, key), window_start=start, hits=max(cost, 0),
    )
    statement = statement.on_conflict_do_update(
        index_elements=["bucket", "key_digest", "window_start"],
        # Never below zero: a "forgive" may land on a fresh window row (CHECK hits >= 0).
        set_={"hits": case((rate_limit_hits.c.hits + cost < 0, 0), else_=rate_limit_hits.c.hits + cost)},
    ).returning(rate_limit_hits.c.hits)
    hits = db.execute(statement).scalar_one()
    if random.random() < 0.01:
        db.execute(delete(rate_limit_hits).where(rate_limit_hits.c.window_start < utc_now() - timedelta(days=2)))
    db.commit()
    return hits, retry_after


def too_many(retry_after: int) -> HTTPException:
    minutes = max(1, math.ceil(retry_after / 60))
    return HTTPException(429, f"Забагато спроб. Спробуй ще раз через {minutes} хв.",
                         headers={"Retry-After": str(retry_after)})


def enforce(db: Session, bucket: str, key: str) -> None:
    hits, retry_after = hit(db, bucket, key)
    if hits > RULES[bucket].limit:
        raise too_many(retry_after)


def forgive(db: Session, bucket: str, key: str) -> None:
    """Undo one counted attempt (a successful login does not count as a failure)."""
    hit(db, bucket, key, cost=-1)


def reset_rate_limits(db: Session) -> None:
    db.execute(delete(rate_limit_hits))
    db.commit()
