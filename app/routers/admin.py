"""Проста адмінпанель: статистика, користувачі, активності, категорії та інтереси."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Activity, Category, Interest, User, activity_capacity
from ..schemas import BlockIn, CatalogIn
from ..security import admin_user, end_all_sessions

# admin_user на рівні роутера: кожен маршрут нижче доступний лише адміністратору.
router = APIRouter(prefix="/api/admin", tags=["Адмінпанель"], dependencies=[Depends(admin_user)])

CATALOGS = {"categories": Category, "interests": Interest}


@router.get("/stats")
def stats(db: Session = Depends(get_db)):
    return dict(db.execute(text("SELECT * FROM v_admin_stats")).mappings().one())


@router.get("/users")
def list_users(q: str | None = Query(None, max_length=100), db: Session = Depends(get_db)):
    query = select(User).order_by(User.created_at.desc()).limit(100)
    if q:
        query = query.where(User.name.icontains(q, autoescape=True) | User.email.icontains(q, autoescape=True))
    return [
        {"id": u.id, "name": u.name, "email": u.email, "role": u.role,
         "is_blocked": u.is_blocked, "created_at": u.created_at.isoformat()}
        for u in db.scalars(query)
    ]


@router.patch("/users/{user_id}")
def set_blocked(user_id: int, data: BlockIn, db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "Користувача не знайдено")
    if user.role == "admin":
        raise HTTPException(409, "Адміністратора заблокувати не можна")
    user.is_blocked = data.is_blocked
    if data.is_blocked:
        end_all_sessions(db, user.id)  # заблокований одразу виходить з усіх пристроїв
    db.commit()
    return {"id": user.id, "is_blocked": user.is_blocked}


@router.get("/activities")
def list_activities(db: Session = Depends(get_db)):
    rows = db.execute(
        select(Activity, User.name, activity_capacity.c.accepted_count)
        .join(User, User.id == Activity.host_id)
        .join(activity_capacity, activity_capacity.c.activity_id == Activity.id)
        .order_by(Activity.starts_at.desc())
        .limit(200)
    )
    return [
        {"id": a.id, "title": a.title, "host": host_name, "starts_at": a.starts_at.isoformat(),
         "status": a.status, "participants": accepted + 1, "max_participants": a.max_participants}
        for a, host_name, accepted in rows
    ]


@router.delete("/activities/{activity_id}", status_code=204)
def delete_activity(activity_id: int, db: Session = Depends(get_db)):
    activity = db.get(Activity, activity_id)
    if activity is None:
        raise HTTPException(404, "Активність не знайдено")
    db.delete(activity)
    db.commit()


@router.post("/{kind}", status_code=201)
def add_catalog_item(kind: Literal["categories", "interests"], data: CatalogIn, db: Session = Depends(get_db)):
    item = CATALOGS[kind](name=data.name)
    db.add(item)
    save_catalog(db)
    return {"id": item.id, "name": item.name}


@router.patch("/{kind}/{item_id}")
def rename_catalog_item(kind: Literal["categories", "interests"], item_id: int, data: CatalogIn,
                        db: Session = Depends(get_db)):
    item = db.get(CATALOGS[kind], item_id)
    if item is None:
        raise HTTPException(404, "Запис не знайдено")
    item.name = data.name
    save_catalog(db)
    return {"id": item.id, "name": item.name}


@router.delete("/{kind}/{item_id}", status_code=204)
def delete_catalog_item(kind: Literal["categories", "interests"], item_id: int, db: Session = Depends(get_db)):
    item = db.get(CATALOGS[kind], item_id)
    if item is None:
        raise HTTPException(404, "Запис не знайдено")
    db.delete(item)
    save_catalog(db)


def save_catalog(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError:
        # UNIQUE(name) або ON DELETE RESTRICT (категорію використовують активності).
        db.rollback()
        raise HTTPException(409, "Така назва вже є, або запис використовується")
