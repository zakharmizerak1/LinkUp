import os, re, secrets
from collections import defaultdict
from dataclasses import dataclass
from contextlib import asynccontextmanager
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Literal
from fastapi import BackgroundTasks, FastAPI, Depends, HTTPException, Path as PathParam, Query, Request, Response
from fastapi.exception_handlers import http_exception_handler, request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import and_, case, false, select, func, or_, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload
from .database import engine, get_db, naive_utc, prepare_sqlite, utc_isoformat, utc_now
from .participation import active_participation, finish_activity, lock_activity, participant_count, require_open, resolve_request
from .privacy_logging import install_geographic_log_filter
from .models import User, Category, Interest, Activity, JoinRequest, Conversation, Message, districts, moderation_actions, user_profiles, account_actions
from . import account_recovery, mailer, passwords, security
from .social import _lock_pair, _lock_users, SocialError
from .api_errors import ApiError
from .social_api import ActivityFormat, social_router
from .profiles import read_profile
from .engagement_api import engagement_router
from .photos import photos_router
from .search_history import history_router
from .notifications import activity_members, notify
from .social_visibility import exact_location_allowed, group_chat_allowed, visible_activity, visible_profile_ids, without_block
from .models import user_interests, user_preferred_categories

@asynccontextmanager
async def lifespan(_app):
    install_geographic_log_filter()
    if engine.dialect.name == "sqlite":
        prepare_sqlite()
    yield

class ApiValidationError(BaseModel):
    code: str = "validation_error"
    detail: str
    fields: dict[str, str] = Field(default_factory=dict)


docs_enabled = security.DEVELOPMENT
app = FastAPI(docs_url="/docs" if docs_enabled else None,
              redoc_url="/redoc" if docs_enabled else None,
              openapi_url="/openapi.json" if docs_enabled else None, lifespan=lifespan, responses={422: {"model": ApiValidationError}}, title="LinkUp API", version="1.0.0", description="Пошук компанії для спільних активностей")

@app.exception_handler(HTTPException)
async def http_error(request: Request, error: HTTPException):
    if not request.url.path.startswith("/api/"):
        return await http_exception_handler(request, error)
    code = getattr(error, "code", None) or {
        400: "bad_request", 401: "auth_required", 403: "forbidden", 404: "not_found",
        409: "conflict", 422: "validation_error", 429: "rate_limited",
    }.get(error.status_code, "request_failed")
    body = {"detail": error.detail, "code": code}
    if getattr(error, "fields", None) is not None:
        body["fields"] = error.fields
    return JSONResponse(status_code=error.status_code, content=body, headers=error.headers)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, error: RequestValidationError):
    if not request.url.path.startswith("/api/"):
        return await request_validation_exception_handler(request, error)
    messages = {
        "missing": "Обов’язкове поле",
        "string_too_short": "Значення закоротке",
        "string_too_long": "Значення задовге",
        "json_invalid": "Некоректний JSON",
    }
    fields = {}
    for issue in error.errors():
        location = issue["loc"]
        field = ".".join(str(part) for part in location[1:]) if issue["type"] != "json_invalid" else ""
        if issue["type"] == "profile_field":
            leaf = issue["ctx"]["field"]
            fields.setdefault(f"{field}.{leaf}" if field else leaf, issue["msg"])
        else:
            fields.setdefault(field or "_request", messages.get(issue["type"], "Некоректне значення"))
    return JSONResponse(status_code=422, content={"detail": "Перевір поля форми", "code": "validation_error", "fields": fields})


@app.middleware("http")
async def csrf_protection(request: Request, call_next):
    reason = security.csrf_failure(request)
    if reason:
        return JSONResponse(status_code=403, content={"detail": "Запит відхилено захистом від CSRF. Онови сторінку й спробуй ще раз.", "code": f"csrf_{reason}"})
    response = await call_next(request)
    # Seed (or repair) the double-submit cookie so login, registration and every form have one.
    session_token = request.cookies.get(security.SESSION_COOKIE)
    if "set-cookie" not in response.headers and not security.csrf_valid_for(request.cookies.get(security.CSRF_COOKIE), session_token):
        security.set_csrf_cookie(response, session_token)
    return response


@app.middleware("http")
async def security_headers(request:Request,call_next):
    response=await call_next(request)
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers["X-Frame-Options"]="DENY"
    response.headers["Referrer-Policy"]="strict-origin-when-cross-origin"
    # Геолокація лише для власного джерела й лише за явною дією користувача (браузер питає дозвіл); стороннім фреймам заборонено.
    response.headers["Permissions-Policy"]="camera=(), microphone=(), geolocation=(self)"
    if request.url.path.startswith("/api/"):
        # Відповідь може задати власну політику (фото: private, no-cache + ETag); інакше — no-store.
        response.headers.setdefault("Cache-Control", "no-store")
    elif request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-cache"
    response.headers.setdefault("Content-Security-Policy", CSP)
    return response
def _map_tiles() -> tuple[str | None, str | None]:
    """FR-029: постачальник тайлів налаштовується. Порожньо — OpenStreetMap (безкоштовно, з атрибуцією,
    за правилами https://operations.osmfoundation.org/policies/tiles/); "off" — карта без підкладки."""
    url = os.getenv("LINKUP_MAP_TILE_URL", "").strip() or "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
    if url.lower() == "off":
        return None, None
    if not re.fullmatch(r"https://[A-Za-z0-9.{}-]+(:\d+)?/[A-Za-z0-9_./{}@-]*", url) or not all(k in url for k in ("{z}", "{x}", "{y}")):
        raise RuntimeError("LINKUP_MAP_TILE_URL must be an https:// template with {z}, {x} and {y}")
    host = url.split("/")[2].replace("{s}", "*")
    if "{" in host:
        raise RuntimeError("LINKUP_MAP_TILE_URL host may only use the {s} placeholder")
    return url, f"https://{host}"


MAP_TILE_URL, MAP_TILE_ORIGIN = _map_tiles()
MAP_ATTRIBUTION = os.getenv("LINKUP_MAP_ATTRIBUTION", "").strip() or "© OpenStreetMap contributors"
MAP_ATTRIBUTION_URL = os.getenv("LINKUP_MAP_ATTRIBUTION_URL", "").strip() or "https://www.openstreetmap.org/copyright"
# Підкладка — єдине стороннє джерело, лише для зображень; скрипти, стилі й запити лишаються 'self'.
CSP = ("default-src 'self'; img-src 'self' data:" + (f" {MAP_TILE_ORIGIN}" if MAP_TILE_ORIGIN else "") +
       "; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; base-uri 'self'; frame-ancestors 'none'")


def load_secret():
    configured=os.getenv("LINKUP_SECRET")
    if configured:
        if len(configured)<32: raise RuntimeError("LINKUP_SECRET має містити щонайменше 32 символи")
        return configured
    if security.PRODUCTION:
        raise RuntimeError("LINKUP_SECRET is required outside LINKUP_ENV=development")
    path=Path(os.getenv("LINKUP_SECRET_FILE", ".linkup_secret"))
    if path.exists(): return path.read_text().strip()
    value=secrets.token_urlsafe(48)
    path.write_text(value)
    try: path.chmod(0o600)
    except OSError: pass
    return value
SECRET = load_secret()
# Argon2id (SEC-008) і перевірка невідомого email проти фіктивного хеша (SEC-006) — у app/passwords.py.
_DUMMY_HASH = passwords.DUMMY_HASH
hash_password = passwords.hash_password
verify_password = passwords.verify_password

def current_auth(request: Request, db: Session = Depends(get_db)) -> security.Auth:
    auth = security.resolve_session(request, db)
    if not auth: raise HTTPException(401,"Потрібна авторизація або сесія завершилась")
    return auth

def current_user(auth: security.Auth = Depends(current_auth)) -> User:
    return auth.user

def optional_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    auth = security.resolve_session(request, db)
    return auth.user if auth else None

app.include_router(social_router(current_user))


def admin_user(user:User=Depends(current_user)) -> User:
    if user.role!="admin": raise HTTPException(403,"Доступ лише для адміністратора")
    return user

app.include_router(engagement_router(current_user, admin_user))
app.include_router(account_recovery.router)
app.include_router(photos_router(current_user))
app.include_router(history_router(current_user))


def trim_text(value):
    return value.strip() if isinstance(value, str) else value


class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=10, max_length=128)
    city: str = Field(default="", max_length=100)
    interest_ids: list[int] = Field(default_factory=list)
    normalize_name = field_validator("name", mode="before")(trim_text)

    @field_validator("email")
    @classmethod
    def validate_email(cls,value):
        value=value.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+",value): raise ValueError("Введи коректну email-адресу")
        return value
class LoginIn(BaseModel):
    email: str = Field(min_length=5,max_length=255)
    password: str = Field(min_length=1,max_length=128)
class PasswordIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=10, max_length=128)
class ProfileIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    city: str = Field(default="", max_length=100)
    bio: str = Field(default="", max_length=1000)
    interest_ids: list[int] = Field(default_factory=list)
    normalize_name = field_validator("name", mode="before")(trim_text)


class ActivityIn(BaseModel):
    title: str = Field(min_length=3, max_length=140)
    description: str = Field(default="", max_length=3000)
    category_id: int
    city: str = Field(min_length=2, max_length=100)
    location: str = Field(default="", max_length=160)
    starts_at: datetime
    max_participants: int = Field(ge=2, le=100)
    district_id: int | None = Field(default=None, gt=0)
    budget: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    age_min: int | None = Field(default=None, ge=0, le=150)
    age_max: int | None = Field(default=None, ge=0, le=150)
    activity_format: ActivityFormat | None = None
    visibility: Literal["public", "private"] = "public"

    normalize_required_text = field_validator("title", "city", mode="before")(trim_text)

    @field_validator("starts_at")
    @classmethod
    def normalize_starts_at(cls, value):
        return naive_utc(value)

class RequestIn(BaseModel): message: str = Field(default="", max_length=500)
class MessageIn(BaseModel): body: str = Field(min_length=1,max_length=2000)
class StatusIn(BaseModel): status: str

def user_dict(u: User):
    return {"id":u.id,"name":u.name,"email":u.email,"city":u.city,"bio":u.bio,"role":u.role,
            "email_verified":u.email_verified_at is not None,"interests":[{"id":i.id,"name":i.name} for i in u.interests]}

@dataclass(frozen=True)
class ListPage:
    enabled: bool
    limit: int
    offset: int

    # Сумісний режим без параметрів сторінки повертає масив, але не більше LEGACY_MAX рядків:
    # жодна відповідь списку не може бути необмеженою. Повні списки — через paginate/limit/offset.
    LEGACY_MAX = 200

    def apply(self, statement):
        if not self.enabled:
            return statement.limit(self.LEGACY_MAX)
        return statement.offset(self.offset).limit(self.limit + 1)

    def respond(self, rows, serialize):
        if not self.enabled:
            return serialize(rows)
        next_offset = self.offset + self.limit if len(rows) > self.limit else None
        return {"items": serialize(rows[:self.limit]), "next_offset": next_offset}


def list_page(
    paginate: bool = False, limit: int | None = Query(default=None, ge=1, le=50),
    offset: int | None = Query(default=None, ge=0, le=2147483647),
):
    return ListPage(paginate or limit is not None or offset is not None, limit or 20, offset or 0)


def activity_dict(a: Activity, db: Session, viewer_id: int | None = None, full=False):
    """Project one activity for one reader. See `activity_items`."""
    return activity_items([a], db, viewer_id, full)[0]


def activity_items(activities, db: Session, viewer_id: int | None = None, full=False):
    """Central, batched activity projection with the H-01 privacy rule (SEC-004).

    Every API that returns an activity goes through here. Only the host and currently accepted
    participants (`active_participation()`) see the exact `location`, coordinates and the
    participant list. Everyone else - guests, outsiders, pending, rejected, withdrawn, removed and
    left users - gets the public view: count, city, district, time and the public `host` card.
    `requests` (the full application list) is added only when the reader is the host.
    """
    if not activities:
        return []
    activity_ids = [activity.id for activity in activities]
    access = select(Activity.id, exact_location_allowed(viewer_id) if viewer_id is not None else
                    false()).where(Activity.id.in_(activity_ids), visible_activity(viewer_id))
    visible = {activity_id: privileged for activity_id, privileged in db.execute(access)}
    stmt = select(JoinRequest).options(joinedload(JoinRequest.user)).where(
        JoinRequest.activity_id.in_([activity.id for activity in activities])
    ).order_by(JoinRequest.created_at, JoinRequest.id)
    if not full:
        relevant = active_participation()
        if viewer_id is not None:
            relevant = or_(relevant, JoinRequest.user_id == viewer_id)
        stmt = stmt.where(relevant)
    by_activity = defaultdict(list)
    for request in db.scalars(stmt):
        by_activity[request.activity_id].append(request)
    others = {r.user_id for requests in by_activity.values() for r in requests}
    allowed = (set(db.scalars(select(User.id).where(User.id.in_(others), without_block(viewer_id, User.id))))
               if viewer_id is not None and others else set())
    return [_serialize_activity(a, by_activity[a.id], viewer_id, full, visible[a.id], allowed)
            if a.id in visible else None for a in activities]


def _serialize_activity(a, requests, viewer_id, full, privileged, allowed):
    accepted_requests = [r for r in requests if r.status == "accepted" and r.ended_at is None]
    accepted = len(accepted_requests)
    mine = next((r for r in requests if r.user_id == viewer_id), None) if viewer_id is not None else None
    is_host = viewer_id is not None and viewer_id == a.host_id
    privileged = bool(privileged)
    result = {"id":a.id,"title":a.title,"description":a.description,"category":{"id":a.category.id,"name":a.category.name},"city":a.city,"location":a.location if privileged else None,"starts_at":utc_isoformat(a.starts_at),"max_participants":a.max_participants,"participant_count":accepted+1,"spots_left":max(0,a.max_participants-accepted-1),"host":{"id":a.host.id,"name":a.host.name,"city":a.host.city},"my_request_status":mine.effective_status if mine else None,"my_request_id":mine.id if mine else None}
    result.update(status=a.status, visibility=a.visibility, district_id=a.district_id,
                  budget=float(a.budget) if a.budget is not None else None,
                  latitude=a.latitude if privileged else None, longitude=a.longitude if privileged else None,
                  age_min=a.age_min, age_max=a.age_max, activity_format=a.activity_format,
                  details_visible=privileged)
    # The participant list is private: the public host card lives in `host`, never here.
    result["participants"] = []
    if privileged:
        result["participants"] = [{"id":a.host.id,"name":a.host.name,"city":a.host.city,"role":"host"}] + [
            {"id": r.user.id, "name": r.user.name, "city": r.user.city, "role": "participant"}
            for r in accepted_requests if r.user_id in allowed
        ]
    if full and is_host:
        result["requests"] = [
            {"id": r.id, "status": r.effective_status, "message": r.message,
             "user": {"id": r.user.id, "name": r.user.name, "city": r.user.city}}
            for r in requests if r.user_id in allowed
        ]
    return result


@app.get("/api/health")
def health(): return {"status":"ok"}


@app.get("/api/map/config")
def map_config():
    """Налаштування підкладки для Leaflet. tiles = null — резервний режим без сторонніх запитів."""
    tiles = None if MAP_TILE_URL is None else {
        "url": MAP_TILE_URL, "attribution": MAP_ATTRIBUTION, "attribution_url": MAP_ATTRIBUTION_URL, "max_zoom": 19,
    }
    # Точну точку зустрічі учасники бачать на карті не ближче за цей масштаб (тайли розкривають область огляду).
    return {"tiles": tiles, "private_max_zoom": 16}

def start_session(response: Response, request: Request, db: Session, user: User) -> None:
    """Rotate: revoke whatever session the browser presented, then issue a fresh one (no fixation)."""
    presented = request.cookies.get(security.SESSION_COOKIE)
    if presented:
        security.revoke_session(db, security.token_digest(presented))
    token = security.create_session(db, user)
    security.prune_sessions(db)
    db.commit()
    security.set_session_cookie(response, token)
    security.set_csrf_cookie(response, token)


@app.get("/api/auth/session")
def auth_session(request: Request, response: Response, db: Session = Depends(get_db)):
    """Boot probe for the browser: never 401, refreshes the CSRF cookie for the current session."""
    auth = security.resolve_session(request, db)
    session_token = request.cookies.get(security.SESSION_COOKIE) if auth and auth.via_cookie else None
    if request.cookies.get(security.SESSION_COOKIE) and not auth:
        security.clear_session_cookie(response)
    security.set_csrf_cookie(response, session_token)
    return {"authenticated": bool(auth), "user": user_dict(auth.user) if auth else None}


@app.post("/api/auth/register", status_code=202)
def register(data: RegisterIn, request: Request, background: BackgroundTasks, db: Session=Depends(get_db)):
    """Нейтральна реєстрація (SEC-007, Q02): однакова відповідь 202 для нової й наявної адреси, без сесії.
    Новий акаунт отримує лист підтвердження; власник наявного — лист «акаунт уже існує» з посиланням
    на встановлення пароля. Пароль хешується в обох гілках, тож час відповіді теж не відрізняється."""
    security.enforce(db, "register_ip", security.client_ip(request))
    email=data.email.strip().lower()
    selected=db.scalars(select(Interest).where(Interest.id.in_(data.interest_ids), Interest.archived.is_(False))).all() if data.interest_ids else []
    if len(selected)!=len(set(data.interest_ids)): raise HTTPException(400,"Один або кілька інтересів не знайдено")
    password_hash=hash_password(data.password)
    existing=db.scalar(select(User).where(User.email==email))
    if existing is None:
        user=User(name=data.name.strip(),email=email,password_hash=password_hash,city=data.city.strip())
        user.interests=selected
        db.add(user)
        try:
            db.flush()
            db.execute(user_profiles.insert().values(user_id=user.id))
            db.commit()
        except IntegrityError:
            db.rollback()  # паралельна реєстрація тієї самої адреси: далі як для наявного акаунта
            existing=db.scalar(select(User).where(User.email==email))
            if existing is None: raise
        else:
            account_recovery.send_verification(db, background, request, user)
            return account_recovery.NEUTRAL
    account_recovery.send_account_exists(db, background, request, existing)
    return account_recovery.NEUTRAL

@app.post("/api/auth/login")
def login(data: LoginIn, request: Request, response: Response, db: Session=Depends(get_db)):
    email = data.email.strip().lower()
    ip = security.client_ip(request)
    user=db.scalar(select(User).where(User.email==email))
    # Count first (atomic, shared by all workers), forgive on success. The per-pair bucket stops
    # guessing from one place. The account-wide bucket is skipped for the owner's trusted device,
    # so attempts distributed over many addresses cannot lock the owner out (AUTH-12 lockout risk).
    buckets = [("login_ip", ip), ("login_pair", f"{email}|{ip}")]
    if not security.trusted_device(request, user.id if user else None):
        buckets.append(("login_email", email))
    for bucket, key in buckets:
        security.enforce(db, bucket, key)
    stored = user.password_hash if user else _DUMMY_HASH
    valid = verify_password(data.password, stored) and user is not None
    if not valid: raise HTTPException(401,"Неправильний email або пароль")
    for bucket, key in buckets:
        security.forgive(db, bucket, key)
    if passwords.needs_rehash(stored):
        # SEC-008: старий PBKDF2 (або застарілі параметри) → Argon2id. Умова на старий хеш не дає
        # перезаписати пароль, який паралельно змінили через відновлення.
        db.execute(update(User).where(User.id == user.id, User.password_hash == stored)
                   .values(password_hash=hash_password(data.password)))
        db.commit()
        db.refresh(user)
    if user.status != "active":
        # Статус розкривається лише після правильного пароля; сесія не створюється.
        raise ApiError(403, "account_suspended", "Акаунт заблоковано адміністратором")
    if user.email_verified_at is None:
        raise ApiError(403, "email_unverified", "Спершу підтвердь email за посиланням з листа. Лист можна надіслати ще раз.")
    start_session(response, request, db, user)
    security.set_device_cookie(response, user.id)
    return {"user":user_dict(user)}

@app.post("/api/auth/logout")
def logout(request: Request, response: Response, auth: security.Auth = Depends(current_auth), db: Session = Depends(get_db)):
    security.revoke_session(db, auth.digest)
    db.commit()
    security.clear_session_cookie(response)
    security.set_csrf_cookie(response, None)
    return {"status":"ok"}

@app.post("/api/auth/logout-all")
def logout_all(response: Response, auth: security.Auth = Depends(current_auth), db: Session = Depends(get_db)):
    security.revoke_user_sessions(db, auth.user.id)
    db.commit()
    security.clear_session_cookie(response)
    security.set_csrf_cookie(response, None)
    return {"status":"ok"}

@app.post("/api/me/password")
def change_password(data: PasswordIn, request: Request, response: Response, background: BackgroundTasks, auth: security.Auth = Depends(current_auth), db: Session = Depends(get_db)):
    user = auth.user
    security.enforce(db, "password_user", str(user.id))
    if not verify_password(data.current_password, user.password_hash):
        raise HTTPException(400, "Поточний пароль неправильний")
    if data.new_password == data.current_password:
        raise HTTPException(422, "Новий пароль має відрізнятися від поточного")
    user.password_hash = hash_password(data.new_password)
    user.token_version += 1
    # Every earlier session dies, including this one; the caller continues on a fresh session.
    security.revoke_user_sessions(db, user.id)
    account_recovery.revoke_tokens(db, user.id)
    db.commit()
    background.add_task(mailer.deliver, mailer.password_changed_mail(user.email, user.name))
    if auth.via_cookie:
        start_session(response, request, db, user)
    return {"status":"ok"}

@app.get("/api/me")
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return user_dict(user) | read_profile(db, user.id)

@app.put("/api/me")
def update_me(data: ProfileIn, user: User=Depends(current_user), db: Session=Depends(get_db)):
    security.enforce(db, "profile_update_hour", str(user.id))
    _lock_users(db, user.id)
    user.name=data.name.strip(); user.city=data.city.strip(); user.bio=data.bio.strip()
    interests=db.scalars(select(Interest).where(Interest.id.in_(data.interest_ids), Interest.archived.is_(False))).all() if data.interest_ids else []
    if len(interests)!=len(set(data.interest_ids)): raise HTTPException(400,"Один або кілька інтересів не знайдено")
    user.interests=interests; db.commit(); db.refresh(user); return user_dict(user)



@app.get("/api/categories")
def categories(db: Session=Depends(get_db)): return [{"id":c.id,"name":c.name} for c in db.scalars(select(Category).where(Category.archived.is_(False)).order_by(Category.name))]

@app.get("/api/interests")
def interests(db: Session=Depends(get_db)): return [{"id":i.id,"name":i.name} for i in db.scalars(select(Interest).where(Interest.archived.is_(False)).order_by(Interest.name))]

@app.get("/api/districts")
def list_districts(db: Session = Depends(get_db)):
    return [dict(row) for row in db.execute(select(districts).order_by(districts.c.name)).mappings()]


@app.get("/api/activities")
def list_activities(
    request: Request,
    city: str | None = Query(default=None, max_length=100),
    category_id: int | None = None,
    from_date: datetime | None = None,
    to_date: datetime | None = None,
    q: str | None = Query(default=None, max_length=100),
    spots: bool = False,
    category_ids: list[int] | None = Query(default=None),
    max_budget: Decimal | None = Query(default=None, ge=0, max_digits=12, decimal_places=2),
    district_id: int | None = Query(default=None, gt=0, le=2147483647),
    sort: Literal["date", "distance", "budget"] = "date",
    lat: float | None = Query(default=None, ge=-90, le=90),
    lon: float | None = Query(default=None, ge=-180, le=180),
    radius_km: float | None = Query(default=None, gt=0, allow_inf_nan=False),
    viewer: User | None = Depends(optional_user),
    page: ListPage = Depends(list_page),
    db: Session = Depends(get_db),
):
    security.enforce(db, "search", f"user:{viewer.id}" if viewer else f"ip:{security.client_ip(request)}")
    viewer_id = viewer.id if viewer else None
    stmt = select(Activity).options(joinedload(Activity.host), joinedload(Activity.category)).where(
        Activity.status == "open", Activity.starts_at >= utc_now(), visible_activity(viewer_id),
    )
    distance = None
    geo = (lat, lon, radius_km)
    if sort == "distance" or any(value is not None for value in geo):
        if any(value is None for value in geo):
            raise HTTPException(422, "Потрібні lat, lon та radius_km")
        if viewer is None:
            raise HTTPException(401, "Потрібна авторизація")
        # Точна точка — лише тим, кому дозволено (H-01); стороннім — публічний центр району плану.
        # Так радіусний пошук не дає змоги трилатерацією вирахувати приватні координати.
        exact = and_(exact_location_allowed(viewer.id), Activity.latitude.is_not(None), Activity.longitude.is_not(None))
        area = districts.alias("geo_district")
        point_lat = case((exact, Activity.latitude), else_=area.c.center_lat)
        point_lon = case((exact, Activity.longitude), else_=area.c.center_lon)
        distance = func.distance_km(lat, lon, point_lat, point_lon)
        stmt = stmt.outerjoin(area, area.c.id == Activity.district_id).add_columns(
            distance.label("distance_km"), case((exact, True), else_=False).label("exact_point"),
        ).where(point_lat.is_not(None), point_lon.is_not(None), distance <= radius_km)
        if sort == "distance":
            stmt = stmt.order_by(distance)
        page = ListPage(True, page.limit, page.offset)
    if sort == "budget":
        # FR-020: спершу дешевші; плани без вказаного бюджету — в кінці (переносимо між SQLite і PostgreSQL).
        stmt = stmt.order_by(Activity.budget.is_(None), Activity.budget)
    stmt = stmt.order_by(Activity.starts_at, Activity.id)
    if city:
        city_term = city.strip()
        stmt = stmt.where(func.linkup_casefold(Activity.city).contains(city_term.casefold(), autoescape=True)
                          if db.get_bind().dialect.name == "sqlite" else Activity.city.icontains(city_term, autoescape=True))
    if category_id is not None or category_ids:
        selected = [*category_ids] if category_ids else []
        if category_id is not None:
            selected.append(category_id)
        stmt = stmt.where(Activity.category_id.in_(selected))
    if max_budget is not None:
        stmt = stmt.where(Activity.budget <= max_budget)
    if from_date: stmt=stmt.where(Activity.starts_at>=naive_utc(from_date))
    if to_date: stmt=stmt.where(Activity.starts_at<=naive_utc(to_date))
    if district_id is not None:
        stmt = stmt.where(Activity.district_id == district_id)
    # FR-019 у межах ADR-008: «місце» — це публічні місто й район. `location` приватне (H-01):
    # пошук по ньому дав би змогу будь-кому перебором вгадувати точні адреси.
    if q:
        # Український регістр: PostgreSQL lower() у UTF-8 це вміє, SQLite lower() — лише ASCII.
        sqlite = db.get_bind().dialect.name == "sqlite"
        term = q.strip()

        def matches(column):
            if sqlite:
                return func.linkup_casefold(column).contains(term.casefold(), autoescape=True)
            return column.icontains(term, autoescape=True)

        district_match = select(districts.c.id).where(matches(districts.c.name))
        stmt = stmt.where(or_(*(matches(column) for column in (Activity.title, Activity.description, Activity.city)),
                              Activity.district_id.in_(district_match)))
    if spots:
        accepted = select(func.count()).where(
            JoinRequest.activity_id == Activity.id, active_participation()
        ).correlate(Activity).scalar_subquery()
        stmt = stmt.where(Activity.max_participants > accepted + 1)
    if distance is not None:
        rows = db.execute(page.apply(stmt)).all()

        def serialize_geo(items):
            cards = activity_items([row[0] for row in items], db, viewer_id)
            return [dict(card, distance_km=round(row.distance_km, 1) if row.exact_point else round(row.distance_km * 2) / 2,
                         distance_approximate=not row.exact_point)
                    for row, card in zip(items, cards) if card is not None]

        return page.respond(rows, serialize_geo)
    rows = db.scalars(page.apply(stmt)).all()
    return page.respond(rows, lambda items: [card for card in activity_items(items, db, viewer_id) if card is not None])


def validate_activity_fields(db: Session, values: dict) -> None:
    district = values.get("district_id")
    if district is not None and db.scalar(select(districts.c.id).where(districts.c.id == district)) is None:
        raise HTTPException(400, "Район не знайдено")
    if (values.get("latitude") is None) != (values.get("longitude") is None):
        raise HTTPException(422, "Широта й довгота задаються разом")
    minimum, maximum = values.get("age_min"), values.get("age_max")
    if minimum is not None and maximum is not None and minimum > maximum:
        raise HTTPException(422, "Мінімальний вік перевищує максимальний")


@app.post("/api/activities", status_code=201)
def create_activity(data: ActivityIn, user: User=Depends(current_user), db: Session=Depends(get_db)):
    security.enforce(db, "activity_create_day", str(user.id))
    if not db.scalar(select(Category.id).where(Category.id == data.category_id, Category.archived.is_(False))): raise HTTPException(400,"Категорію не знайдено")
    if data.starts_at<=utc_now(): raise HTTPException(400,"Дата активності має бути в майбутньому")
    values=data.model_dump(); values.update(city=data.city.strip(),title=data.title.strip(),location=data.location.strip())
    validate_activity_fields(db, values)
    activity=Activity(**values,host_id=user.id)
    db.add(activity); db.flush(); db.add(Conversation(activity_id=activity.id)); db.commit(); db.refresh(activity)
    return activity_dict(db.scalar(select(Activity).options(joinedload(Activity.host),joinedload(Activity.category)).where(Activity.id==activity.id)),db,user.id,True)

@app.get("/api/activities/{activity_id}")
def get_activity(activity_id: int, viewer: User | None = Depends(optional_user), db: Session=Depends(get_db)):
    a=db.scalar(select(Activity).options(joinedload(Activity.host),joinedload(Activity.category)).where(Activity.id==activity_id, visible_activity(viewer.id if viewer else None)))
    if not a: raise HTTPException(404,"Активність не знайдено")
    if a.status == "cancelled" and (not viewer or not can_chat(a.id, viewer, db)):
        raise HTTPException(404, "Активність не знайдено")
    card = activity_dict(a, db, viewer.id if viewer else None, full=bool(viewer and viewer.id == a.host_id))
    if card is None:
        raise HTTPException(404, "Активність не знайдено")
    return card

@app.put("/api/activities/{activity_id}")
def update_activity(activity_id: int, data: ActivityIn, user: User=Depends(current_user), db: Session=Depends(get_db)):
    security.enforce(db, "activity_update_hour", str(user.id))
    a = lock_activity(db, activity_id)
    if db.scalar(select(Activity.id).where(Activity.id == activity_id, visible_activity(user.id))) is None:
        raise HTTPException(404, "Активність не знайдено")
    if a.host_id!=user.id: raise HTTPException(403,"Редагувати може лише автор")
    require_open(a)
    if not db.scalar(select(Category.id).where(Category.id == data.category_id, Category.archived.is_(False))): raise HTTPException(400,"Категорію не знайдено")
    if data.starts_at <= utc_now(): raise HTTPException(400,"Дата активності має бути в майбутньому")
    if data.max_participants < participant_count(db, a.id):
        raise HTTPException(400, "Ліміт не може бути меншим за кількість учасників")
    optional = ("district_id", "budget", "latitude", "longitude", "age_min", "age_max", "activity_format", "visibility")
    values = data.model_dump()
    for field in optional:
        if field not in data.model_fields_set:
            values[field] = getattr(a, field)
    validate_activity_fields(db, values)
    for key, value in values.items():
        setattr(a, key, value)
    changed = db.is_modified(a)
    a.city=data.city.strip(); a.title=data.title.strip(); a.location=data.location.strip()
    if changed or db.is_modified(a):
        notify(db, "activity_updated", user.id, activity_members(db, a.id), activity_id=a.id)
    db.commit(); db.refresh(a); return activity_dict(db.scalar(select(Activity).options(joinedload(Activity.host),joinedload(Activity.category)).where(Activity.id==a.id)),db,user.id,True)

@app.delete("/api/activities/{activity_id}",status_code=204)
def delete_activity(activity_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    a = lock_activity(db, activity_id)
    if db.scalar(select(Activity.id).where(Activity.id == activity_id, visible_activity(user.id))) is None:
        raise HTTPException(404, "Активність не знайдено")
    if a.host_id != user.id:
        raise HTTPException(403, "Скасувати може лише організатор")
    notify(db, "activity_cancelled", user.id, activity_members(db, a.id, pending=True), activity_id=a.id)
    finish_activity(db, a, "cancelled")
    db.commit()


@app.post("/api/activities/{activity_id}/complete", status_code=204)
def complete_activity(activity_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    activity = lock_activity(db, activity_id)
    if db.scalar(select(Activity.id).where(Activity.id == activity_id, visible_activity(user.id))) is None:
        raise HTTPException(404, "Активність не знайдено")
    if activity.host_id != user.id:
        raise HTTPException(403, "Завершити може лише організатор")
    if activity.starts_at > utc_now():
        raise HTTPException(409, "Активність ще не почалася")
    notify(db, "activity_completed", user.id, activity_members(db, activity.id), activity_id=activity.id)
    finish_activity(db, activity, "completed")
    db.commit()


@app.delete("/api/activities/{activity_id}/participants/{participant_id}", status_code=204)
def remove_participant(activity_id: int, participant_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    security.enforce(db, "decision_hour", str(user.id))
    activity = lock_activity(db, activity_id)
    member_leaving = participant_id == user.id and can_chat(activity_id, user, db)
    if not member_leaving and db.scalar(
        select(Activity.id).where(Activity.id == activity_id, visible_activity(user.id))
    ) is None:
        raise HTTPException(404, "Активність не знайдено")
    if activity.host_id != user.id and participant_id != user.id:
        raise HTTPException(403, "Потрібні права організатора або учасника")
    require_open(activity)
    request = db.scalar(select(JoinRequest).where(
        JoinRequest.activity_id == activity.id, JoinRequest.user_id == participant_id, active_participation()
    ))
    if request is None:
        raise HTTPException(404, "Учасника не знайдено")
    request.end_reason = "left" if participant_id == user.id else "removed"
    request.ended_at = utc_now()
    recipient = activity.host_id if participant_id == user.id else participant_id
    notify(db, "member_left" if participant_id == user.id else "member_removed",
           user.id, [recipient], activity_id=activity_id)
    db.commit()

@app.post("/api/activities/{activity_id}/requests",status_code=201)
def request_join(activity_id:int,data:RequestIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    security.enforce(db, "join_day", str(user.id))
    host_id = db.scalar(select(Activity.host_id).where(Activity.id == activity_id, visible_activity(user.id)))
    if host_id is None:
        raise HTTPException(404, "Активність не знайдено")
    if host_id != user.id:
        try:
            _lock_pair(db, user.id, host_id)
        except SocialError as exc:
            raise HTTPException(404, "Активність не знайдено") from exc
    a = lock_activity(db, activity_id)
    if db.scalar(select(Activity.id).where(Activity.id == activity_id, visible_activity(user.id))) is None:
        raise HTTPException(404, "Активність не знайдено")
    if a.host_id==user.id: raise HTTPException(400,"Автор уже є учасником")
    require_open(a)
    existing=db.scalar(select(JoinRequest).where(JoinRequest.activity_id==activity_id,JoinRequest.user_id==user.id))
    if existing: raise HTTPException(409,"Ви вже подавали заявку")
    if participant_count(db, a.id) >= a.max_participants:
        raise HTTPException(409, "Вільних місць немає")
    r=JoinRequest(activity_id=activity_id,user_id=user.id,message=data.message.strip()); db.add(r)
    notify(db, "join_requested", user.id, [a.host_id], activity_id=a.id)
    db.commit(); db.refresh(r)
    return {"id":r.id,"status":r.effective_status,"message":r.message}

@app.patch("/api/requests/{request_id}")
def update_request(request_id:int,data:StatusIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    security.enforce(db, "decision_hour", str(user.id))
    target = db.execute(select(JoinRequest.user_id, Activity.id, Activity.host_id).join(
        Activity, Activity.id == JoinRequest.activity_id,
    ).where(JoinRequest.id == request_id, visible_activity(user.id))).one_or_none()
    if target is None:
        raise HTTPException(404, "Заявку не знайдено")
    applicant, activity_id, host_id = target
    if user.id in (host_id, applicant) and host_id != applicant:
        try:
            _lock_pair(db, host_id, applicant)
        except SocialError as exc:
            raise HTTPException(404, "Заявку не знайдено") from exc
        lock_activity(db, activity_id)
        if db.scalar(select(Activity.id).where(Activity.id == activity_id,
                                                visible_activity(applicant))) is None:
            raise HTTPException(404, "Заявку не знайдено")
    request = resolve_request(db, request_id, user.id, data.status)
    notify(db, f"join_{data.status}", user.id, [host_id if data.status == "withdrawn" else applicant],
           activity_id=activity_id)
    db.commit()
    return {"id": request.id, "status": request.effective_status}

@app.get("/api/my/activities")
def my_activities(user: User = Depends(current_user), db: Session = Depends(get_db),
                  page: ListPage = Depends(list_page)):
    stmt = select(Activity).options(joinedload(Activity.host), joinedload(Activity.category)).where(
        Activity.host_id == user.id, Activity.moderation_hidden.is_(False)
    ).order_by(Activity.starts_at, Activity.id)
    return page.respond(db.scalars(page.apply(stmt)).all(),
                        lambda items: [card for card in activity_items(items, db, user.id, full=True) if card is not None])


@app.get("/api/my/requests")
def my_requests(user: User = Depends(current_user), db: Session = Depends(get_db),
                page: ListPage = Depends(list_page)):
    stmt = select(JoinRequest).options(
        joinedload(JoinRequest.activity).joinedload(Activity.host),
        joinedload(JoinRequest.activity).joinedload(Activity.category),
    ).join(Activity, Activity.id == JoinRequest.activity_id).where(
        JoinRequest.user_id == user.id, visible_activity(user.id),
    ).order_by(JoinRequest.created_at.desc(), JoinRequest.id.desc())

    def serialize(rows):
        cards = activity_items([row.activity for row in rows], db, user.id)
        return [{"id": row.id, "status": row.effective_status, "message": row.message,
                 "created_at": utc_isoformat(row.created_at), "activity": card}
                for row, card in zip(rows, cards) if card is not None]

    return page.respond(db.scalars(page.apply(stmt)).all(), serialize)


def can_chat(activity_id: int, user: User, db: Session) -> bool:
    return db.scalar(select(Activity.id).where(Activity.id == activity_id, group_chat_allowed(user.id))) is not None


@app.get("/api/chats")
def list_chats(include_restricted: bool = False, user: User = Depends(current_user),
               db: Session = Depends(get_db),
               page: ListPage = Depends(list_page)):
    stmt = select(Activity).join(Activity.conversation).options(
        joinedload(Activity.host), joinedload(Activity.category), joinedload(Activity.conversation)
    ).where(group_chat_allowed(user.id)).order_by(
        Activity.starts_at.desc(), Activity.id.desc()
    )

    if not include_restricted:
        stmt = stmt.where(visible_activity(user.id))

    def serialize(rows):
        if not rows:
            return []
        cards = activity_items(rows, db, user.id)
        conversation_ids = [row.conversation.id for row in rows]
        ranked = select(Message.id, func.row_number().over(
            partition_by=Message.conversation_id, order_by=(Message.created_at.desc(), Message.id.desc())
        ).label("position")).where(Message.conversation_id.in_(conversation_ids), without_block(user.id, Message.sender_id)).subquery()
        latest = {message.conversation_id: message for message in db.scalars(
            select(Message).join(ranked, ranked.c.id == Message.id).where(ranked.c.position == 1)
        )}
        result = []
        for row, card in zip(rows, cards):
            if card is None and not include_restricted:
                continue
            conversation_id = row.conversation.id
            last = latest.get(conversation_id)
            result.append({"conversation_id": conversation_id, "activity": card, "last_message": (
                {"body": last.body, "created_at": utc_isoformat(last.created_at), "sender_id": last.sender_id}
                if last else None
            )})
        return result

    return page.respond(db.scalars(page.apply(stmt)).all(), serialize)


@app.get("/api/chats/{conversation_id}/messages")
def get_messages(conversation_id:int,user:User=Depends(current_user),db:Session=Depends(get_db),limit:int=Query(default=100,ge=1,le=200)):
    conversation=db.get(Conversation,conversation_id)
    if not conversation or not can_chat(conversation.activity_id,user,db): raise HTTPException(404,"Чат не знайдено")
    membership = select(Activity.id).where(Activity.id == conversation.activity_id, group_chat_allowed(user.id)).exists()
    rows = db.scalars(select(Message).options(joinedload(Message.sender)).where(
        Message.conversation_id == conversation_id, membership, without_block(user.id, Message.sender_id)
    ).order_by(Message.created_at.desc(), Message.id.desc()).limit(limit)).all()
    rows=list(reversed(rows))
    return [{"id":m.id,"body":m.body,"created_at":utc_isoformat(m.created_at),"sender":{"id":m.sender.id,"name":m.sender.name}} for m in rows]

@app.post("/api/chats/{conversation_id}/messages",status_code=201)
def send_message(conversation_id:int,data:MessageIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    conversation=db.get(Conversation,conversation_id)
    if not conversation or not can_chat(conversation.activity_id,user,db): raise HTTPException(404,"Чат не знайдено")
    security.enforce(db, "message_minute", str(user.id))
    security.enforce(db, "message_day", str(user.id))
    _lock_users(db, user.id)
    activity = lock_activity(db, conversation.activity_id)
    if activity.status != "open" or not can_chat(activity.id, user, db):
        raise HTTPException(404, "Чат не знайдено")
    body=data.body.strip()
    if not body: raise HTTPException(422,"Повідомлення не може бути порожнім")
    message=Message(conversation_id=conversation_id,sender_id=user.id,body=body)
    db.add(message)
    db.flush()
    notify(db, "group_message", user.id, [activity.host_id, *activity_members(db, activity.id)],
           group_message_id=message.id)
    db.commit();db.refresh(message)
    return {"id":message.id,"body":message.body,"created_at":utc_isoformat(message.created_at),"sender":{"id":user.id,"name":user.name}}

@app.get("/api/admin/overview")
def admin_overview(_:User=Depends(admin_user),db:Session=Depends(get_db)):
    return {
        "users": db.scalar(select(func.count(User.id))),
        "activities": db.scalar(select(func.count(Activity.id))),
        "completed_activities": db.scalar(select(func.count(Activity.id)).where(Activity.status == "completed")),
        "pending_requests": db.scalar(select(func.count(JoinRequest.id)).join(Activity).where(
            JoinRequest.status == "pending", JoinRequest.ended_at.is_(None),
            Activity.status == "open", Activity.starts_at > utc_now(),
        )),
    }

@app.get("/api/admin/users")
def admin_users(_:User=Depends(admin_user),db:Session=Depends(get_db),limit:int=Query(default=100,ge=1,le=250),offset:int=Query(default=0,ge=0)):
    rows=db.scalars(select(User).order_by(User.created_at.desc(), User.id.desc()).offset(offset).limit(limit)).all()
    return [{"id":u.id,"name":u.name,"email":u.email,"city":u.city,"role":u.role,"status":u.status,"created_at":utc_isoformat(u.created_at)} for u in rows]


class AccountStatusIn(BaseModel):
    status: Literal["active", "suspended"]
    reason: str = Field(min_length=1, max_length=500)
    normalize_reason = field_validator("reason", mode="before")(trim_text)


@app.patch("/api/admin/users/{user_id}/status")
def admin_set_user_status(user_id: int = PathParam(gt=0), data: AccountStatusIn = ..., admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    """FR-044 / AUTH-12: блокування й відновлення акаунта з причиною в журналі та відкликанням сесій."""
    if user_id == admin.id:
        raise ApiError(422, "self_action", "Не можна змінити статус власного акаунта")
    try:
        _lock_users(db, admin.id, user_id)
    except SocialError:
        raise ApiError(404, "not_found", "Користувача не знайдено") from None
    target = db.get(User, user_id)
    if target is None:
        raise ApiError(404, "not_found", "Користувача не знайдено")
    if target.role == "admin":
        raise ApiError(409, "conflict", "Статус адміністратора змінюється лише вручну на сервері")
    if target.status == data.status:
        raise ApiError(409, "conflict", "Акаунт уже має цей статус")
    target.status = data.status
    if data.status == "suspended":
        security.revoke_user_sessions(db, target.id)
    db.execute(account_actions.insert().values(
        actor_id=admin.id, user_id=target.id, action="suspend" if data.status == "suspended" else "restore",
        reason=data.reason, created_at=utc_now(),
    ))
    db.commit()
    return {"id": target.id, "status": target.status}


class CatalogItemIn(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=80)
    archived: bool | None = None
    normalize_name = field_validator("name", mode="before")(trim_text)


CATALOG = {"categories": Category, "interests": Interest}


@app.get("/api/admin/catalog")
def admin_catalog(admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    """FR-045: довідники разом з архівованими значеннями (вони малі, тому без сторінок)."""
    return {kind: [{"id": row.id, "name": row.name, "archived": row.archived}
                   for row in db.scalars(select(model).order_by(model.name, model.id))]
            for kind, model in CATALOG.items()}


@app.post("/api/admin/catalog/{kind}", status_code=201)
def admin_catalog_create(kind: Literal["categories", "interests"], data: CatalogItemIn, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    if not data.name:
        raise ApiError(422, "validation_error", "Вкажи назву", {"name": "Обовʼязкове поле"})
    row = CATALOG[kind](name=data.name)
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ApiError(409, "conflict", "Така назва вже є") from None
    return {"id": row.id, "name": row.name, "archived": row.archived}


@app.patch("/api/admin/catalog/{kind}/{item_id}")
def admin_catalog_update(kind: Literal["categories", "interests"], item_id: int = PathParam(gt=0), data: CatalogItemIn = ..., admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    """Перейменування або архівація. Архівне значення зникає з публічних довідників, але старі звʼязки лишаються."""
    row = db.get(CATALOG[kind], item_id, with_for_update=True)
    if row is None:
        raise ApiError(404, "not_found", "Значення не знайдено")
    if data.name is not None:
        row.name = data.name
    if data.archived is not None:
        row.archived = data.archived
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ApiError(409, "conflict", "Така назва вже є") from None
    return {"id": row.id, "name": row.name, "archived": row.archived}


@app.get("/api/users/{user_id}/activities")
def user_history(user_id: int = PathParam(gt=0), viewer: User = Depends(current_user), db: Session = Depends(get_db),
                 limit: int = Query(default=20, ge=1, le=50), offset: int = Query(default=0, ge=0, le=2147483647)):
    """FR-012: завершені плани, де людина була організатором або підтвердженим учасником.

    Власник бачить свою історію завжди. Інші — лише якщо профіль їм видимий (завершена анкета, без блокування)
    і власник увімкнув `show_history`. Кожен план додатково проходить `visible_activity` читача, а картка —
    звичайну проєкцію H-01 (без адреси для сторонніх).
    """
    if viewer.id != user_id:
        allowed = db.scalar(select(user_profiles.c.user_id).where(
            user_profiles.c.user_id == user_id, user_profiles.c.show_history.is_(True),
            user_profiles.c.user_id.in_(visible_profile_ids(viewer.id)),
        ))
        if allowed is None:
            raise ApiError(404, "not_found", "Історія недоступна")
    took_part = select(JoinRequest.activity_id).where(JoinRequest.user_id == user_id, JoinRequest.status == "accepted")
    stmt = select(Activity).options(joinedload(Activity.host), joinedload(Activity.category)).where(
        Activity.status == "completed", visible_activity(viewer.id),
        or_(Activity.host_id == user_id, Activity.id.in_(took_part)),
    ).order_by(Activity.starts_at.desc(), Activity.id.desc())
    rows = db.scalars(stmt.offset(offset).limit(limit + 1)).unique().all()
    return ListPage(True, limit, offset).respond(rows, lambda items: activity_items(items, db, viewer.id))


@app.get("/api/recommendations/activities")
def activity_feed(viewer: User = Depends(current_user), db: Session = Depends(get_db),
                  limit: int = Query(default=20, ge=1, le=50), offset: int = Query(default=0, ge=0, le=2147483647)):
    """FR-026: персональна стрічка — доступні майбутні відкриті плани з улюблених категорій користувача
    або від організаторів зі спільними інтересами; без власних планів і тих, куди вже подано заявку."""
    security.enforce(db, "search", f"user:{viewer.id}")
    mine = select(user_interests.c.interest_id).where(user_interests.c.user_id == viewer.id)
    hosts_alike = select(user_interests.c.user_id).where(user_interests.c.interest_id.in_(mine))
    preferred = select(user_preferred_categories.c.category_id).where(user_preferred_categories.c.user_id == viewer.id)
    applied = select(JoinRequest.activity_id).where(JoinRequest.user_id == viewer.id)
    stmt = select(Activity).options(joinedload(Activity.host), joinedload(Activity.category)).where(
        Activity.status == "open", Activity.starts_at >= utc_now(), visible_activity(viewer.id),
        Activity.host_id != viewer.id, Activity.id.not_in(applied),
        or_(Activity.category_id.in_(preferred), Activity.host_id.in_(hosts_alike)),
    ).order_by(Activity.category_id.in_(preferred).desc(), Activity.starts_at, Activity.id)
    rows = db.scalars(stmt.offset(offset).limit(limit + 1)).unique().all()
    return ListPage(True, limit, offset).respond(rows, lambda items: activity_items(items, db, viewer.id))


@app.get("/api/admin/account-actions")
def admin_account_actions(admin: User = Depends(admin_user), db: Session = Depends(get_db),
                          limit: int = Query(default=20, ge=1, le=50), offset: int = Query(default=0, ge=0, le=2147483647)):
    table = account_actions
    rows = db.execute(select(table).order_by(table.c.created_at.desc(), table.c.id.desc())
                      .offset(offset).limit(limit + 1)).mappings().all()
    return ListPage(True, limit, offset).respond(rows, lambda items: [dict(row, created_at=utc_isoformat(row.created_at)) for row in items])

@app.get("/api/admin/activities")
def admin_activities(_:User=Depends(admin_user),db:Session=Depends(get_db),limit:int=Query(default=100,ge=1,le=250),offset:int=Query(default=0,ge=0)):
    rows=db.scalars(select(Activity).options(joinedload(Activity.host),joinedload(Activity.category)).where(visible_activity(None)).order_by(Activity.created_at.desc(), Activity.id.desc()).offset(offset).limit(limit)).unique().all()
    return [card for card in activity_items(rows, db) if card is not None]

@app.get("/api/admin/actions")
def admin_actions(
    admin: User = Depends(admin_user), db: Session = Depends(get_db),
    limit: int = Query(default=20, ge=1, le=50), offset: int = Query(default=0, ge=0, le=2147483647),
):
    table = moderation_actions
    rows = db.execute(select(table).order_by(table.c.created_at.desc(), table.c.id.desc())
                      .offset(offset).limit(limit + 1)).mappings().all()
    return ListPage(True, limit, offset).respond(rows, lambda items: [
        dict(row, created_at=utc_isoformat(row.created_at)) for row in items
    ])


class AdminCancelIn(BaseModel):
    reason: str = Field(min_length=1, max_length=500)
    normalize_reason = field_validator("reason", mode="before")(trim_text)


@app.delete("/api/admin/activities/{activity_id}", status_code=204)
def admin_delete_activity(
    activity_id: int, data: AdminCancelIn, admin: User = Depends(admin_user), db: Session = Depends(get_db),
):
    _lock_users(db, admin.id)
    activity = lock_activity(db, activity_id)
    if activity.visibility != "public":
        raise HTTPException(404, "Активність не знайдено")
    notify(db, "activity_cancelled", admin.id, activity_members(db, activity.id, pending=True), activity_id=activity.id)
    finish_activity(db, activity, "cancelled")
    db.execute(moderation_actions.insert().values(
        actor_id=admin.id, target_activity_id=activity.id, action="cancel_activity",
        reason=data.reason, created_at=utc_now()
    ))
    db.commit()

ROOT=Path(__file__).parent
app.mount("/static",StaticFiles(directory=ROOT/"static"),name="static")
@app.get("/",include_in_schema=False)
def index():
    return FileResponse(ROOT / "static" / "index.html", headers={"Cache-Control": "no-cache"})


@app.get("/activities/{activity_id}", include_in_schema=False)
def activity_page(activity_id: str):
    """Пряма адреса плану. Некоректний ID — та сама HTML-оболонка зі статусом 404 (сторінка «не знайдено»),
    а не JSON-помилка валідації."""
    if not re.fullmatch(r"[1-9][0-9]{0,9}", activity_id):
        return FileResponse(ROOT / "static" / "index.html", status_code=404, headers={"Cache-Control": "no-cache"})
    return index()

@app.get("/{page}",include_in_schema=False)
def frontend_page(page:str):
    if page not in {"explore","how","profile","my-activities","chats","welcome","admin","people","friends","notifications","verify-email","reset-password","forgot-password"}: raise HTTPException(404,"Сторінку не знайдено")
    return index()
