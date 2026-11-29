import base64, hashlib, hmac, json, os, re, secrets
from collections import defaultdict
from dataclasses import dataclass
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, Depends, HTTPException, Header, Path as PathParam, Query, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload
from .database import engine, get_db, naive_utc, prepare_sqlite, utc_isoformat, utc_now
from .participation import active_participation, finish_activity, lock_activity, participant_count, require_open, resolve_request
from .models import User, Category, Interest, Activity, JoinRequest, Conversation, Message, districts, moderation_actions, user_profiles

@asynccontextmanager
async def lifespan(_app):
    if engine.dialect.name == "sqlite":
        prepare_sqlite()
    yield

class ApiValidationError(BaseModel):
    detail: str
    fields: dict[str, str] = Field(default_factory=dict)


docs_enabled = os.getenv("LINKUP_ENV", "").strip().lower() in {"dev", "development"}
app = FastAPI(docs_url="/docs" if docs_enabled else None,
              redoc_url="/redoc" if docs_enabled else None,
              openapi_url="/openapi.json" if docs_enabled else None, lifespan=lifespan, responses={422: {"model": ApiValidationError}}, title="LinkUp API", version="1.0.0", description="Пошук компанії для спільних активностей")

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
        fields.setdefault(field or "_request", messages.get(issue["type"], "Некоректне значення"))
    return JSONResponse(status_code=422, content={"detail": "Перевір поля форми", "fields": fields})


@app.middleware("http")
async def security_headers(request:Request,call_next):
    response=await call_next(request)
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers["X-Frame-Options"]="DENY"
    response.headers["Referrer-Policy"]="strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"]="camera=(), microphone=(), geolocation=()"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    elif request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-cache"
    response.headers["Content-Security-Policy"]="default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; base-uri 'self'; frame-ancestors 'none'"
    return response
def load_secret():
    configured=os.getenv("LINKUP_SECRET")
    if configured:
        if len(configured)<32: raise RuntimeError("LINKUP_SECRET має містити щонайменше 32 символи")
        return configured
    path=Path(os.getenv("LINKUP_SECRET_FILE", ".linkup_secret"))
    if path.exists(): return path.read_text().strip()
    value=secrets.token_urlsafe(48)
    path.write_text(value)
    try: path.chmod(0o600)
    except OSError: pass
    return value
SECRET = load_secret()
_attempts: dict[str,list[float]]={}

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    key = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 310_000)
    return "pbkdf2_sha256$310000$" + base64.urlsafe_b64encode(salt + key).decode()

def verify_password(password: str, stored: str) -> bool:
    try:
        if stored.startswith("pbkdf2_sha256$"):
            _,rounds,encoded=stored.split("$",2);iterations=int(rounds)
        else:  # hashes issued by the first local build remain valid
            encoded=stored;iterations=180_000
        raw = base64.urlsafe_b64decode(encoded.encode()); salt, expected = raw[:16], raw[16:]
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations)
        return hmac.compare_digest(expected, actual)
    except Exception:
        return False

def token_for(user: User) -> str:
    payload = base64.urlsafe_b64encode(json.dumps({"sub": user.id, "ver":user.token_version, "exp": int((datetime.now(timezone.utc)+timedelta(hours=12)).timestamp())}).encode()).decode().rstrip("=")
    sig = hmac.new(SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return payload + "." + sig

def user_from_header(authorization: Optional[str], db: Session) -> Optional[User]:
    if not authorization or not authorization.startswith("Bearer "):
        return None
    try:
        payload, signature = authorization[7:].split(".")
        expected = hmac.new(SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()
        data = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        if not hmac.compare_digest(signature, expected) or data["exp"] < int(datetime.now(timezone.utc).timestamp()): raise ValueError()
        user = db.get(User, int(data["sub"]))
        if not user or data.get("ver")!=user.token_version: raise ValueError()
        return user
    except Exception:
        return None

def current_user(authorization: Optional[str] = Header(default=None), db: Session = Depends(get_db)) -> User:
    user=user_from_header(authorization,db)
    if not user: raise HTTPException(401,"Потрібна авторизація або токен недійсний")
    return user

def admin_user(user:User=Depends(current_user)) -> User:
    if user.role!="admin": raise HTTPException(403,"Доступ лише для адміністратора")
    return user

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
    activity_format: str | None = Field(default=None, max_length=32)

    normalize_required_text = field_validator("title", "city", mode="before")(trim_text)

    @field_validator("starts_at")
    @classmethod
    def normalize_starts_at(cls, value):
        return naive_utc(value)

class RequestIn(BaseModel): message: str = Field(default="", max_length=500)
class MessageIn(BaseModel): body: str = Field(min_length=1,max_length=2000)
class StatusIn(BaseModel): status: str

def user_dict(u: User):
    return {"id":u.id,"name":u.name,"email":u.email,"city":u.city,"bio":u.bio,"role":u.role,"interests":[{"id":i.id,"name":i.name} for i in u.interests]}

@dataclass(frozen=True)
class ListPage:
    enabled: bool
    limit: int
    offset: int

    def apply(self, statement):
        if not self.enabled:
            return statement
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
    return activity_items([a], db, viewer_id, full)[0]


def activity_items(activities, db: Session, viewer_id: int | None = None, full=False):
    if not activities:
        return []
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
    return [_serialize_activity(a, by_activity[a.id], viewer_id, full) for a in activities]


def _serialize_activity(a, requests, viewer_id, full):
    accepted_requests = [r for r in requests if r.status == "accepted" and r.ended_at is None]
    accepted = len(accepted_requests)
    mine = next((r.effective_status for r in requests if r.user_id == viewer_id), None)
    result = {"id":a.id,"title":a.title,"description":a.description,"category":{"id":a.category.id,"name":a.category.name},"city":a.city,"location":a.location,"starts_at":utc_isoformat(a.starts_at),"max_participants":a.max_participants,"participant_count":accepted+1,"spots_left":max(0,a.max_participants-accepted-1),"host":{"id":a.host.id,"name":a.host.name,"city":a.host.city},"my_request_status":mine}
    result.update(status=a.status, district_id=a.district_id,
                  budget=float(a.budget) if a.budget is not None else None,
                  latitude=a.latitude, longitude=a.longitude,
                  age_min=a.age_min, age_max=a.age_max, activity_format=a.activity_format)
    result["participants"]=[{"id":a.host.id,"name":a.host.name,"city":a.host.city,"role":"host"}]
    result["participants"] += [
        {"id": r.user.id, "name": r.user.name, "city": r.user.city, "role": "participant"}
        for r in accepted_requests
    ]
    if full:
        result["requests"] = [
            {"id": r.id, "status": r.effective_status, "message": r.message,
             "user": {"id": r.user.id, "name": r.user.name, "city": r.user.city}}
            for r in requests
        ]
    return result


@app.get("/api/health")
def health(): return {"status":"ok"}

def rate_limit(request: Request, action: str, limit=8, window=300):
    now=datetime.now(timezone.utc).timestamp(); key=f"{request.client.host if request.client else 'unknown'}:{action}"
    attempts=[stamp for stamp in _attempts.get(key,[]) if now-stamp<window]
    if len(attempts)>=limit: raise HTTPException(429,"Забагато спроб. Спробуй ще раз за кілька хвилин.")
    attempts.append(now); _attempts[key]=attempts

@app.post("/api/auth/register", status_code=201)
def register(data: RegisterIn, request: Request, db: Session=Depends(get_db)):
    rate_limit(request,"register")
    email=data.email.strip().lower()
    if db.scalar(select(User).where(User.email==email)): raise HTTPException(409,"Ця електронна адреса вже зареєстрована")
    user=User(name=data.name.strip(),email=email,password_hash=hash_password(data.password),city=data.city.strip())
    selected=db.scalars(select(Interest).where(Interest.id.in_(data.interest_ids))).all() if data.interest_ids else []
    if len(selected)!=len(set(data.interest_ids)): raise HTTPException(400,"Один або кілька інтересів не знайдено")
    user.interests=selected
    db.add(user)
    try:
        db.flush()
        db.execute(user_profiles.insert().values(user_id=user.id))
        db.commit()
    except IntegrityError:
        db.rollback()
        if db.scalar(select(User.id).where(User.email == email)) is not None:
            raise HTTPException(409, "Ця електронна адреса вже зареєстрована")
        raise
    db.refresh(user)
    return {"token":token_for(user),"user":user_dict(user)}

@app.post("/api/auth/login")
def login(data: LoginIn, request: Request, db: Session=Depends(get_db)):
    rate_limit(request,"login")
    user=db.scalar(select(User).where(User.email==data.email.strip().lower()))
    if not user or not verify_password(data.password,user.password_hash): raise HTTPException(401,"Неправильний email або пароль")
    return {"token":token_for(user),"user":user_dict(user)}

@app.post("/api/auth/logout")
def logout(user:User=Depends(current_user),db:Session=Depends(get_db)):
    user.token_version+=1;db.commit();return {"status":"ok"}

@app.get("/api/me")
def me(user: User=Depends(current_user)): return user_dict(user)

@app.put("/api/me")
def update_me(data: ProfileIn, user: User=Depends(current_user), db: Session=Depends(get_db)):
    user.name=data.name.strip(); user.city=data.city.strip(); user.bio=data.bio.strip()
    interests=db.scalars(select(Interest).where(Interest.id.in_(data.interest_ids))).all() if data.interest_ids else []
    if len(interests)!=len(set(data.interest_ids)): raise HTTPException(400,"Один або кілька інтересів не знайдено")
    user.interests=interests; db.commit(); db.refresh(user); return user_dict(user)

@app.get("/api/users/{user_id}")
def get_user(user_id: int, db: Session=Depends(get_db)):
    user=db.get(User,user_id)
    if not user: raise HTTPException(404,"Користувача не знайдено")
    return {"id":user.id,"name":user.name,"city":user.city,"bio":user.bio,"interests":[i.name for i in user.interests]}

@app.get("/api/categories")
def categories(db: Session=Depends(get_db)): return [{"id":c.id,"name":c.name} for c in db.scalars(select(Category).order_by(Category.name))]

@app.get("/api/interests")
def interests(db: Session=Depends(get_db)): return [{"id":i.id,"name":i.name} for i in db.scalars(select(Interest).order_by(Interest.name))]

@app.get("/api/districts")
def list_districts(db: Session = Depends(get_db)):
    return [dict(row) for row in db.execute(select(districts).order_by(districts.c.name)).mappings()]


@app.get("/api/activities")
def list_activities(
    city: str | None = Query(default=None, max_length=100),
    category_id: int | None = None,
    from_date: datetime | None = None,
    to_date: datetime | None = None,
    q: str | None = Query(default=None, max_length=100),
    spots: bool = False,
    category_ids: list[int] | None = Query(default=None),
    max_budget: Decimal | None = Query(default=None, ge=0, max_digits=12, decimal_places=2),
    authorization: str | None = Header(default=None),
    page: ListPage = Depends(list_page),
    db: Session = Depends(get_db),
):
    viewer=user_from_header(authorization,db)
    stmt=select(Activity).options(joinedload(Activity.host),joinedload(Activity.category)).where(Activity.status == "open", Activity.starts_at>=utc_now()).order_by(Activity.starts_at, Activity.id)
    if city: stmt=stmt.where(Activity.city.icontains(city.strip(), autoescape=True))
    if category_id is not None or category_ids:
        selected = [*category_ids] if category_ids else []
        if category_id is not None:
            selected.append(category_id)
        stmt = stmt.where(Activity.category_id.in_(selected))
    if max_budget is not None:
        stmt = stmt.where(Activity.budget <= max_budget)
    if from_date: stmt=stmt.where(Activity.starts_at>=naive_utc(from_date))
    if to_date: stmt=stmt.where(Activity.starts_at<=naive_utc(to_date))
    if q:
        stmt = stmt.where(or_(*(column.icontains(q, autoescape=True)
                               for column in (Activity.title, Activity.description, Activity.location))))
    if spots:
        accepted = select(func.count()).where(
            JoinRequest.activity_id == Activity.id, active_participation()
        ).correlate(Activity).scalar_subquery()
        stmt = stmt.where(Activity.max_participants > accepted + 1)
    rows = db.scalars(page.apply(stmt)).all()
    return page.respond(rows, lambda items: activity_items(items, db, viewer.id if viewer else None))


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
    if not db.get(Category,data.category_id): raise HTTPException(400,"Категорію не знайдено")
    if data.starts_at<=utc_now(): raise HTTPException(400,"Дата активності має бути в майбутньому")
    values=data.model_dump(); values.update(city=data.city.strip(),title=data.title.strip(),location=data.location.strip())
    validate_activity_fields(db, values)
    activity=Activity(**values,host_id=user.id)
    db.add(activity); db.flush(); db.add(Conversation(activity_id=activity.id)); db.commit(); db.refresh(activity)
    return activity_dict(db.scalar(select(Activity).options(joinedload(Activity.host),joinedload(Activity.category)).where(Activity.id==activity.id)),db,user.id,True)

@app.get("/api/activities/{activity_id}")
def get_activity(activity_id: int, authorization: Optional[str]=Header(default=None), db: Session=Depends(get_db)):
    a=db.scalar(select(Activity).options(joinedload(Activity.host),joinedload(Activity.category)).where(Activity.id==activity_id))
    if not a: raise HTTPException(404,"Активність не знайдено")
    viewer=user_from_header(authorization,db)
    if a.status == "cancelled" and (not viewer or not can_chat(a.id, viewer, db)):
        raise HTTPException(404, "Активність не знайдено")
    return activity_dict(a,db,viewer.id if viewer else None,full=bool(viewer and viewer.id==a.host_id))

@app.put("/api/activities/{activity_id}")
def update_activity(activity_id: int, data: ActivityIn, user: User=Depends(current_user), db: Session=Depends(get_db)):
    a = lock_activity(db, activity_id)
    if a.host_id!=user.id: raise HTTPException(403,"Редагувати може лише автор")
    require_open(a)
    if not db.get(Category,data.category_id): raise HTTPException(400,"Категорію не знайдено")
    if data.starts_at <= utc_now(): raise HTTPException(400,"Дата активності має бути в майбутньому")
    if data.max_participants < participant_count(db, a.id):
        raise HTTPException(400, "Ліміт не може бути меншим за кількість учасників")
    optional = ("district_id", "budget", "latitude", "longitude", "age_min", "age_max", "activity_format")
    values = data.model_dump()
    for field in optional:
        if field not in data.model_fields_set:
            values[field] = getattr(a, field)
    validate_activity_fields(db, values)
    for key, value in values.items():
        setattr(a, key, value)
    a.city=data.city.strip(); a.title=data.title.strip(); a.location=data.location.strip()
    db.commit(); db.refresh(a); return activity_dict(db.scalar(select(Activity).options(joinedload(Activity.host),joinedload(Activity.category)).where(Activity.id==a.id)),db,user.id,True)

@app.delete("/api/activities/{activity_id}",status_code=204)
def delete_activity(activity_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    a = lock_activity(db, activity_id)
    if a.host_id != user.id:
        raise HTTPException(403, "Скасувати може лише організатор")
    finish_activity(db, a, "cancelled")
    db.commit()


@app.post("/api/activities/{activity_id}/complete", status_code=204)
def complete_activity(activity_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    activity = lock_activity(db, activity_id)
    if activity.host_id != user.id:
        raise HTTPException(403, "Завершити може лише організатор")
    if activity.starts_at > utc_now():
        raise HTTPException(409, "Активність ще не почалася")
    finish_activity(db, activity, "completed")
    db.commit()


@app.delete("/api/activities/{activity_id}/participants/{participant_id}", status_code=204)
def remove_participant(activity_id: int, participant_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    activity = lock_activity(db, activity_id)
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
    db.commit()

@app.post("/api/activities/{activity_id}/requests",status_code=201)
def request_join(activity_id:int,data:RequestIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    a = lock_activity(db, activity_id)
    if a.host_id==user.id: raise HTTPException(400,"Автор уже є учасником")
    require_open(a)
    existing=db.scalar(select(JoinRequest).where(JoinRequest.activity_id==activity_id,JoinRequest.user_id==user.id))
    if existing: raise HTTPException(409,"Ви вже подавали заявку")
    if participant_count(db, a.id) >= a.max_participants:
        raise HTTPException(409, "Вільних місць немає")
    r=JoinRequest(activity_id=activity_id,user_id=user.id,message=data.message.strip()); db.add(r); db.commit(); db.refresh(r)
    return {"id":r.id,"status":r.effective_status,"message":r.message}

@app.patch("/api/requests/{request_id}")
def update_request(request_id:int,data:StatusIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    request = resolve_request(db, request_id, user.id, data.status)
    db.commit()
    return {"id": request.id, "status": request.effective_status}

@app.get("/api/my/activities")
def my_activities(user: User = Depends(current_user), db: Session = Depends(get_db),
                  page: ListPage = Depends(list_page)):
    stmt = select(Activity).options(joinedload(Activity.host), joinedload(Activity.category)).where(
        Activity.host_id == user.id
    ).order_by(Activity.starts_at, Activity.id)
    return page.respond(db.scalars(page.apply(stmt)).all(),
                        lambda items: activity_items(items, db, user.id, full=True))


@app.get("/api/my/requests")
def my_requests(user: User = Depends(current_user), db: Session = Depends(get_db),
                page: ListPage = Depends(list_page)):
    stmt = select(JoinRequest).options(
        joinedload(JoinRequest.activity).joinedload(Activity.host),
        joinedload(JoinRequest.activity).joinedload(Activity.category),
    ).where(JoinRequest.user_id == user.id).order_by(JoinRequest.created_at.desc(), JoinRequest.id.desc())

    def serialize(rows):
        cards = activity_items([row.activity for row in rows], db, user.id)
        return [{"id": row.id, "status": row.effective_status, "message": row.message,
                 "created_at": utc_isoformat(row.created_at), "activity": card}
                for row, card in zip(rows, cards)]

    return page.respond(db.scalars(page.apply(stmt)).all(), serialize)


def can_chat(activity_id:int,user:User,db:Session)->bool:
    activity=db.get(Activity,activity_id)
    if not activity: return False
    if activity.host_id==user.id: return True
    return db.scalar(select(JoinRequest.id).where(JoinRequest.activity_id==activity_id,JoinRequest.user_id==user.id,active_participation())) is not None

@app.get("/api/chats")
def list_chats(user: User = Depends(current_user), db: Session = Depends(get_db),
               page: ListPage = Depends(list_page)):
    accepted_ids = select(JoinRequest.activity_id).where(JoinRequest.user_id == user.id, active_participation())
    stmt = select(Activity).join(Activity.conversation).options(
        joinedload(Activity.host), joinedload(Activity.category), joinedload(Activity.conversation)
    ).where(or_(Activity.host_id == user.id, Activity.id.in_(accepted_ids))).order_by(
        Activity.starts_at.desc(), Activity.id.desc()
    )

    def serialize(rows):
        if not rows:
            return []
        cards = activity_items(rows, db, user.id)
        conversation_ids = [row.conversation.id for row in rows]
        ranked = select(Message.id, func.row_number().over(
            partition_by=Message.conversation_id, order_by=(Message.created_at.desc(), Message.id.desc())
        ).label("position")).where(Message.conversation_id.in_(conversation_ids)).subquery()
        latest = {message.conversation_id: message for message in db.scalars(
            select(Message).join(ranked, ranked.c.id == Message.id).where(ranked.c.position == 1)
        )}
        result = []
        for row, card in zip(rows, cards):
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
    rows=db.scalars(select(Message).options(joinedload(Message.sender)).where(Message.conversation_id==conversation_id).order_by(Message.created_at.desc(),Message.id.desc()).limit(limit)).all()
    rows=list(reversed(rows))
    return [{"id":m.id,"body":m.body,"created_at":utc_isoformat(m.created_at),"sender":{"id":m.sender.id,"name":m.sender.name}} for m in rows]

@app.post("/api/chats/{conversation_id}/messages",status_code=201)
def send_message(conversation_id:int,data:MessageIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    conversation=db.get(Conversation,conversation_id)
    if not conversation or not can_chat(conversation.activity_id,user,db): raise HTTPException(404,"Чат не знайдено")
    activity = lock_activity(db, conversation.activity_id)
    if activity.status != "open" or not can_chat(activity.id, user, db):
        raise HTTPException(404, "Чат не знайдено")
    body=data.body.strip()
    if not body: raise HTTPException(422,"Повідомлення не може бути порожнім")
    message=Message(conversation_id=conversation_id,sender_id=user.id,body=body)
    db.add(message);db.commit();db.refresh(message)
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
    return [{"id":u.id,"name":u.name,"email":u.email,"city":u.city,"role":u.role,"created_at":utc_isoformat(u.created_at)} for u in rows]

@app.get("/api/admin/activities")
def admin_activities(_:User=Depends(admin_user),db:Session=Depends(get_db),limit:int=Query(default=100,ge=1,le=250),offset:int=Query(default=0,ge=0)):
    rows=db.scalars(select(Activity).options(joinedload(Activity.host),joinedload(Activity.category)).order_by(Activity.created_at.desc(), Activity.id.desc()).offset(offset).limit(limit)).unique().all()
    return activity_items(rows, db)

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
    activity = lock_activity(db, activity_id)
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
def activity_page(activity_id: int = PathParam(gt=0)):
    return index()

@app.get("/{page}",include_in_schema=False)
def frontend_page(page:str):
    if page not in {"explore","how","profile","my-activities","chats","welcome","admin"}: raise HTTPException(404,"Сторінку не знайдено")
    return index()
