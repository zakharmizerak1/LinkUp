import base64, hashlib, hmac, json, os, re, secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, Depends, HTTPException, Header, Query, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, func, inspect, text, or_
from sqlalchemy.orm import Session, joinedload
from .database import Base, engine, get_db, utc_now, SessionLocal
from .models import User, Category, Interest, Activity, JoinRequest, Conversation, Message

Base.metadata.create_all(bind=engine)
with engine.begin() as connection:
    user_columns={column["name"] for column in inspect(engine).get_columns("users")}
    if "role" not in user_columns: connection.execute(text("ALTER TABLE users ADD COLUMN role VARCHAR(20) NOT NULL DEFAULT 'user'"))
    if "token_version" not in user_columns: connection.execute(text("ALTER TABLE users ADD COLUMN token_version INTEGER NOT NULL DEFAULT 0"))
with SessionLocal() as startup_db:
    existing_conversations=set(startup_db.scalars(select(Conversation.activity_id)))
    for activity_id in startup_db.scalars(select(Activity.id)):
        if activity_id not in existing_conversations: startup_db.add(Conversation(activity_id=activity_id))
    startup_db.commit()
app = FastAPI(title="LinkUp API", version="1.0.0", description="Пошук компанії для спільних активностей")

@app.middleware("http")
async def security_headers(request:Request,call_next):
    response=await call_next(request)
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers["X-Frame-Options"]="DENY"
    response.headers["Referrer-Policy"]="strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"]="camera=(), microphone=(), geolocation=()"
    if request.url.path.startswith("/api/"): response.headers["Cache-Control"]="no-store"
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

class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=10, max_length=128)
    city: str = Field(default="", max_length=100)
    interest_ids: list[int] = Field(default_factory=list)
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
class ActivityIn(BaseModel):
    title: str = Field(min_length=3, max_length=140)
    description: str = Field(default="", max_length=3000)
    category_id: int
    city: str = Field(min_length=2, max_length=100)
    location: str = Field(default="", max_length=160)
    starts_at: datetime
    max_participants: int = Field(ge=2, le=100)
class RequestIn(BaseModel): message: str = Field(default="", max_length=500)
class MessageIn(BaseModel): body: str = Field(min_length=1,max_length=2000)
class StatusIn(BaseModel): status: str

def user_dict(u: User):
    return {"id":u.id,"name":u.name,"email":u.email,"city":u.city,"bio":u.bio,"role":u.role,"interests":[{"id":i.id,"name":i.name} for i in u.interests]}

def activity_dict(a: Activity, db: Session, viewer_id: int | None = None, full=False):
    accepted = db.scalar(select(func.count(JoinRequest.id)).where(JoinRequest.activity_id==a.id, JoinRequest.status=="accepted")) or 0
    mine = db.scalar(select(JoinRequest.status).where(JoinRequest.activity_id==a.id, JoinRequest.user_id==viewer_id)) if viewer_id else None
    result = {"id":a.id,"title":a.title,"description":a.description,"category":{"id":a.category.id,"name":a.category.name},"city":a.city,"location":a.location,"starts_at":a.starts_at.isoformat(),"max_participants":a.max_participants,"participant_count":accepted+1,"spots_left":max(0,a.max_participants-accepted-1),"host":{"id":a.host.id,"name":a.host.name,"city":a.host.city},"my_request_status":mine}
    result["participants"]=[{"id":a.host.id,"name":a.host.name,"city":a.host.city,"role":"host"}]
    accepted_requests=db.scalars(select(JoinRequest).options(joinedload(JoinRequest.user)).where(JoinRequest.activity_id==a.id,JoinRequest.status=="accepted").order_by(JoinRequest.created_at)).all()
    result["participants"] += [{"id":r.user.id,"name":r.user.name,"city":r.user.city,"role":"participant"} for r in accepted_requests]
    if full:
        requests = db.scalars(select(JoinRequest).options(joinedload(JoinRequest.user)).where(JoinRequest.activity_id==a.id).order_by(JoinRequest.created_at)).all()
        result["requests"]=[{"id":r.id,"status":r.status,"message":r.message,"user":{"id":r.user.id,"name":r.user.name,"city":r.user.city}} for r in requests]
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
    db.add(user); db.commit(); db.refresh(user)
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

@app.get("/api/activities")
def list_activities(city: str|None=None, category_id: int|None=None, from_date: datetime|None=None, to_date: datetime|None=None, q: str|None=None, spots: bool=False, authorization: Optional[str]=Header(default=None), db: Session=Depends(get_db)):
    viewer=user_from_header(authorization,db)
    stmt=select(Activity).options(joinedload(Activity.host),joinedload(Activity.category)).where(Activity.starts_at>=utc_now()).order_by(Activity.starts_at)
    if city: stmt=stmt.where(Activity.city.ilike(f"%{city.strip()}%"))
    if category_id: stmt=stmt.where(Activity.category_id==category_id)
    if from_date: stmt=stmt.where(Activity.starts_at>=from_date)
    if to_date: stmt=stmt.where(Activity.starts_at<=to_date)
    if q: stmt=stmt.where(Activity.title.ilike(f"%{q}%") | Activity.description.ilike(f"%{q}%"))
    items=db.scalars(stmt).unique().all(); result=[activity_dict(a,db,viewer.id if viewer else None) for a in items]
    return [a for a in result if a["spots_left"]>0] if spots else result

@app.post("/api/activities", status_code=201)
def create_activity(data: ActivityIn, user: User=Depends(current_user), db: Session=Depends(get_db)):
    if not db.get(Category,data.category_id): raise HTTPException(400,"Категорію не знайдено")
    if data.starts_at.replace(tzinfo=None)<utc_now(): raise HTTPException(400,"Дата активності має бути в майбутньому")
    values=data.model_dump(); values.update(city=data.city.strip(),title=data.title.strip(),location=data.location.strip())
    activity=Activity(**values,host_id=user.id)
    db.add(activity); db.flush(); db.add(Conversation(activity_id=activity.id)); db.commit(); db.refresh(activity)
    return activity_dict(db.scalar(select(Activity).options(joinedload(Activity.host),joinedload(Activity.category)).where(Activity.id==activity.id)),db,user.id,True)

@app.get("/api/activities/{activity_id}")
def get_activity(activity_id: int, authorization: Optional[str]=Header(default=None), db: Session=Depends(get_db)):
    a=db.scalar(select(Activity).options(joinedload(Activity.host),joinedload(Activity.category)).where(Activity.id==activity_id))
    if not a: raise HTTPException(404,"Активність не знайдено")
    viewer=user_from_header(authorization,db)
    return activity_dict(a,db,viewer.id if viewer else None,full=bool(viewer and viewer.id==a.host_id))

@app.put("/api/activities/{activity_id}")
def update_activity(activity_id: int, data: ActivityIn, user: User=Depends(current_user), db: Session=Depends(get_db)):
    a=db.get(Activity,activity_id)
    if not a: raise HTTPException(404,"Активність не знайдено")
    if a.host_id!=user.id: raise HTTPException(403,"Редагувати може лише автор")
    if not db.get(Category,data.category_id): raise HTTPException(400,"Категорію не знайдено")
    if data.starts_at.replace(tzinfo=None)<utc_now(): raise HTTPException(400,"Дата активності має бути в майбутньому")
    accepted=db.scalar(select(func.count(JoinRequest.id)).where(JoinRequest.activity_id==a.id,JoinRequest.status=="accepted")) or 0
    if data.max_participants < accepted + 1: raise HTTPException(400,"Ліміт не може бути меншим за кількість учасників")
    for key,value in data.model_dump().items(): setattr(a,key,value)
    a.city=data.city.strip(); a.title=data.title.strip(); a.location=data.location.strip()
    db.commit(); db.refresh(a); return activity_dict(db.scalar(select(Activity).options(joinedload(Activity.host),joinedload(Activity.category)).where(Activity.id==a.id)),db,user.id,True)

@app.delete("/api/activities/{activity_id}",status_code=204)
def delete_activity(activity_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    a=db.get(Activity,activity_id)
    if not a: raise HTTPException(404,"Активність не знайдено")
    if a.host_id!=user.id: raise HTTPException(403,"Видалити може лише автор")
    db.delete(a); db.commit()

@app.post("/api/activities/{activity_id}/requests",status_code=201)
def request_join(activity_id:int,data:RequestIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    a=db.get(Activity,activity_id)
    if not a: raise HTTPException(404,"Активність не знайдено")
    if a.host_id==user.id: raise HTTPException(400,"Автор уже є учасником")
    if a.starts_at<utc_now(): raise HTTPException(400,"Активність уже відбулася")
    existing=db.scalar(select(JoinRequest).where(JoinRequest.activity_id==activity_id,JoinRequest.user_id==user.id))
    if existing: raise HTTPException(409,"Ви вже подавали заявку")
    accepted=db.scalar(select(func.count(JoinRequest.id)).where(JoinRequest.activity_id==activity_id,JoinRequest.status=="accepted")) or 0
    if accepted+1>=a.max_participants: raise HTTPException(409,"Вільних місць немає")
    r=JoinRequest(activity_id=activity_id,user_id=user.id,message=data.message.strip()); db.add(r); db.commit(); db.refresh(r)
    return {"id":r.id,"status":r.status,"message":r.message}

@app.patch("/api/requests/{request_id}")
def update_request(request_id:int,data:StatusIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    if data.status not in ("accepted","rejected"): raise HTTPException(400,"Статус має бути accepted або rejected")
    r=db.get(JoinRequest,request_id)
    if not r: raise HTTPException(404,"Заявку не знайдено")
    if r.activity.host_id!=user.id: raise HTTPException(403,"Заявки може розглядати лише автор активності")
    if r.status!="pending": raise HTTPException(409,"Заявку вже розглянуто")
    if data.status=="accepted":
        accepted=db.scalar(select(func.count(JoinRequest.id)).where(JoinRequest.activity_id==r.activity_id,JoinRequest.status=="accepted")) or 0
        if accepted+1>=r.activity.max_participants: raise HTTPException(409,"Вільних місць немає")
    r.status=data.status; db.commit(); return {"id":r.id,"status":r.status}

@app.get("/api/my/activities")
def my_activities(user:User=Depends(current_user),db:Session=Depends(get_db)):
    rows=db.scalars(select(Activity).options(joinedload(Activity.host),joinedload(Activity.category)).where(Activity.host_id==user.id).order_by(Activity.starts_at)).unique().all()
    return [activity_dict(a,db,user.id,True) for a in rows]

@app.get("/api/my/requests")
def my_requests(user:User=Depends(current_user),db:Session=Depends(get_db)):
    rows=db.scalars(select(JoinRequest).options(joinedload(JoinRequest.activity).joinedload(Activity.host),joinedload(JoinRequest.activity).joinedload(Activity.category)).where(JoinRequest.user_id==user.id).order_by(JoinRequest.created_at.desc())).all()
    return [{"id":r.id,"status":r.status,"message":r.message,"created_at":r.created_at.isoformat(),"activity":activity_dict(r.activity,db,user.id)} for r in rows]

def can_chat(activity_id:int,user:User,db:Session)->bool:
    activity=db.get(Activity,activity_id)
    if not activity: return False
    if activity.host_id==user.id: return True
    return db.scalar(select(JoinRequest.id).where(JoinRequest.activity_id==activity_id,JoinRequest.user_id==user.id,JoinRequest.status=="accepted")) is not None

@app.get("/api/chats")
def list_chats(user:User=Depends(current_user),db:Session=Depends(get_db)):
    accepted_ids=select(JoinRequest.activity_id).where(JoinRequest.user_id==user.id,JoinRequest.status=="accepted")
    activities=db.scalars(select(Activity).options(joinedload(Activity.host),joinedload(Activity.category),joinedload(Activity.conversation)).where(or_(Activity.host_id==user.id,Activity.id.in_(accepted_ids))).order_by(Activity.starts_at.desc())).unique().all()
    result=[]
    for activity in activities:
        conversation=activity.conversation
        if not conversation: continue
        last=db.scalar(select(Message).where(Message.conversation_id==conversation.id).order_by(Message.created_at.desc(),Message.id.desc()).limit(1))
        result.append({"conversation_id":conversation.id,"activity":activity_dict(activity,db,user.id),"last_message":({"body":last.body,"created_at":last.created_at.isoformat(),"sender_id":last.sender_id} if last else None)})
    return result

@app.get("/api/chats/{conversation_id}/messages")
def get_messages(conversation_id:int,user:User=Depends(current_user),db:Session=Depends(get_db),limit:int=Query(default=100,ge=1,le=200)):
    conversation=db.get(Conversation,conversation_id)
    if not conversation or not can_chat(conversation.activity_id,user,db): raise HTTPException(404,"Чат не знайдено")
    rows=db.scalars(select(Message).options(joinedload(Message.sender)).where(Message.conversation_id==conversation_id).order_by(Message.created_at.desc(),Message.id.desc()).limit(limit)).all()
    rows=list(reversed(rows))
    return [{"id":m.id,"body":m.body,"created_at":m.created_at.isoformat(),"sender":{"id":m.sender.id,"name":m.sender.name}} for m in rows]

@app.post("/api/chats/{conversation_id}/messages",status_code=201)
def send_message(conversation_id:int,data:MessageIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    conversation=db.get(Conversation,conversation_id)
    if not conversation or not can_chat(conversation.activity_id,user,db): raise HTTPException(404,"Чат не знайдено")
    body=data.body.strip()
    if not body: raise HTTPException(422,"Повідомлення не може бути порожнім")
    message=Message(conversation_id=conversation_id,sender_id=user.id,body=body)
    db.add(message);db.commit();db.refresh(message)
    return {"id":message.id,"body":message.body,"created_at":message.created_at.isoformat(),"sender":{"id":user.id,"name":user.name}}

@app.get("/api/admin/overview")
def admin_overview(_:User=Depends(admin_user),db:Session=Depends(get_db)):
    return {"users":db.scalar(select(func.count(User.id))) or 0,"activities":db.scalar(select(func.count(Activity.id))) or 0,"pending_requests":db.scalar(select(func.count(JoinRequest.id)).where(JoinRequest.status=="pending")) or 0}

@app.get("/api/admin/users")
def admin_users(_:User=Depends(admin_user),db:Session=Depends(get_db),limit:int=Query(default=100,ge=1,le=250),offset:int=Query(default=0,ge=0)):
    rows=db.scalars(select(User).order_by(User.created_at.desc()).offset(offset).limit(limit)).all()
    return [{"id":u.id,"name":u.name,"email":u.email,"city":u.city,"role":u.role,"created_at":u.created_at.isoformat()} for u in rows]

@app.get("/api/admin/activities")
def admin_activities(_:User=Depends(admin_user),db:Session=Depends(get_db),limit:int=Query(default=100,ge=1,le=250),offset:int=Query(default=0,ge=0)):
    rows=db.scalars(select(Activity).options(joinedload(Activity.host),joinedload(Activity.category)).order_by(Activity.created_at.desc()).offset(offset).limit(limit)).unique().all()
    return [activity_dict(a,db,full=False) for a in rows]

@app.delete("/api/admin/activities/{activity_id}",status_code=204)
def admin_delete_activity(activity_id:int,_:User=Depends(admin_user),db:Session=Depends(get_db)):
    a=db.get(Activity,activity_id)
    if not a: raise HTTPException(404,"Активність не знайдено")
    db.delete(a);db.commit()

ROOT=Path(__file__).parent
app.mount("/static",StaticFiles(directory=ROOT/"static"),name="static")
@app.get("/",include_in_schema=False)
def index(): return FileResponse(ROOT/"static"/"index.html")

@app.get("/{page}",include_in_schema=False)
def frontend_page(page:str):
    if page not in {"explore","how","profile","my-activities","chats","welcome","admin"}: raise HTTPException(404,"Сторінку не знайдено")
    return FileResponse(ROOT/"static"/"index.html")
