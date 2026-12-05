"""Активності: пошук, перегляд, створення, редагування, видалення, завершення.

Приватність місця зустрічі: точну адресу й точку на карті бачать лише організатор
і прийняті учасники. Решта бачить район і його центр на карті.
"""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Activity, District, JoinRequest, User, activity_capacity
from ..schemas import ActivityIn
from ..security import current_user, now, optional_user

router = APIRouter(prefix="/api", tags=["Активності"])


def activity_query():
    """Активність + ім'я організатора + вільні місця (представлення) + центр району.

    Кожен рядок результату має іменовані поля: row.Activity, row.host_name, row.free_places,
    row.center_lat, row.center_lon.
    """
    return (
        select(Activity, User.name.label("host_name"), activity_capacity.c.free_places,
               District.center_lat, District.center_lon)
        .join(User, User.id == Activity.host_id)
        .join(activity_capacity, activity_capacity.c.activity_id == Activity.id)
        .join(District, District.id == Activity.district_id)
    )


def my_statuses(db: Session, viewer: User | None, activity_ids: list[int]) -> dict[int, str]:
    """Статус моїх заявок для списку активностей: {activity_id: 'pending' | 'accepted' | ...}."""
    if viewer is None or not activity_ids:
        return {}
    rows = db.execute(select(JoinRequest.activity_id, JoinRequest.status).where(
        JoinRequest.user_id == viewer.id, JoinRequest.activity_id.in_(activity_ids)))
    return dict(rows.all())


def viewer_role(activity: Activity, viewer: User | None, request_status: str | None) -> str | None:
    if viewer is None:
        return None
    if activity.host_id == viewer.id:
        return "host"
    return request_status


def card(row, role: str | None) -> dict:
    """Коротка картка активності для списків. row — рядок з activity_query()."""
    activity = row.Activity
    exact = role in ("host", "accepted") and activity.latitude is not None
    return {
        "id": activity.id,
        "title": activity.title,
        "category_id": activity.category_id,
        "district_id": activity.district_id,
        "starts_at": activity.starts_at.isoformat(),
        "max_participants": activity.max_participants,
        "free_places": row.free_places,
        "status": activity.status,
        "host": {"id": activity.host_id, "name": row.host_name},
        "my_role": role,
        "point": {
            "lat": float(activity.latitude if exact else row.center_lat),
            "lon": float(activity.longitude if exact else row.center_lon),
            "exact": exact,
        },
    }


@router.get("/activities")
def search_activities(
    q: str | None = Query(None, max_length=100),
    category_id: int | None = None,
    district_id: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    offset: int = Query(0, ge=0),
    limit: int = Query(12, ge=1, le=50),
    viewer: User | None = Depends(optional_user),
    db: Session = Depends(get_db),
):
    """Пошук майбутніх відкритих активностей за назвою, категорією, районом і датою."""
    query = activity_query().where(Activity.status == "open", Activity.starts_at > now())
    if q:
        query = query.where(Activity.title.icontains(q.strip(), autoescape=True))
    if category_id is not None:
        query = query.where(Activity.category_id == category_id)
    if district_id is not None:
        query = query.where(Activity.district_id == district_id)
    # Дата за київським часом, а не за UTC.
    local_date = func.date(func.timezone("Europe/Kyiv", Activity.starts_at))
    if date_from is not None:
        query = query.where(local_date >= date_from)
    if date_to is not None:
        query = query.where(local_date <= date_to)

    rows = db.execute(query.order_by(Activity.starts_at, Activity.id).offset(offset).limit(limit + 1)).all()
    has_more = len(rows) > limit
    rows = rows[:limit]
    statuses = my_statuses(db, viewer, [row.Activity.id for row in rows])
    items = [card(row, viewer_role(row.Activity, viewer, statuses.get(row.Activity.id))) for row in rows]
    return {"items": items, "has_more": has_more}


@router.get("/activities/{activity_id}")
def read_activity(activity_id: int, viewer: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    row = db.execute(activity_query().where(Activity.id == activity_id)).first()
    if row is None:
        raise HTTPException(404, "Активність не знайдено")
    activity = row.Activity
    my_request = None
    if viewer is not None:
        my_request = db.scalar(select(JoinRequest).where(
            JoinRequest.activity_id == activity_id, JoinRequest.user_id == viewer.id))
    role = viewer_role(activity, viewer, my_request.status if my_request else None)

    result = card(row, role)
    result["description"] = activity.description
    result["is_past"] = activity.starts_at <= now()
    # Точну адресу бачать лише організатор і прийняті учасники.
    result["location"] = activity.location if role in ("host", "accepted") else None
    result["my_request_id"] = my_request.id if my_request else None
    # Список учасників бачать лише користувачі, які увійшли.
    result["participants"] = []
    if viewer is not None:
        participants = db.execute(
            select(User.id, User.name, User.avatar_file)
            .join(JoinRequest, JoinRequest.user_id == User.id)
            .where(JoinRequest.activity_id == activity_id, JoinRequest.status == "accepted")
            .order_by(User.name)
        )
        result["participants"] = [
            {"id": uid, "name": name, "has_avatar": avatar is not None} for uid, name, avatar in participants
        ]
    return result


def fill(activity: Activity, data: ActivityIn) -> None:
    activity.title = data.title
    activity.description = data.description
    activity.category_id = data.category_id
    activity.district_id = data.district_id
    activity.location = data.location
    activity.latitude = data.latitude
    activity.longitude = data.longitude
    activity.starts_at = data.starts_at
    activity.max_participants = data.max_participants


def save(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(422, "Невідома категорія або район, або координати задано лише частково")


@router.post("/activities", status_code=201)
def create_activity(data: ActivityIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    activity = Activity(host_id=user.id)
    fill(activity, data)
    db.add(activity)
    save(db)
    return {"id": activity.id}


def own_activity(db: Session, activity_id: int, user: User) -> Activity:
    """Активність, яку змінює її організатор. Рядок блокується до кінця транзакції (FOR UPDATE)."""
    activity = db.scalar(select(Activity).where(Activity.id == activity_id).with_for_update())
    if activity is None:
        raise HTTPException(404, "Активність не знайдено")
    if activity.host_id != user.id:
        raise HTTPException(403, "Змінювати активність може лише організатор")
    return activity


def capacity(db: Session, activity_id: int):
    """Рядок представлення v_activity_capacity: row.accepted_count і row.free_places.

    Місця рахує лише представлення, щоб формула «максимум − 1 − прийняті» була в одному місці.
    """
    return db.execute(select(activity_capacity).where(activity_capacity.c.activity_id == activity_id)).one()


@router.put("/activities/{activity_id}")
def update_activity(activity_id: int, data: ActivityIn, user: User = Depends(current_user),
                    db: Session = Depends(get_db)):
    activity = own_activity(db, activity_id, user)
    if activity.status != "open":
        raise HTTPException(409, "Завершену активність змінювати не можна")
    if data.max_participants - 1 < capacity(db, activity_id).accepted_count:
        raise HTTPException(409, "Учасників уже більше, ніж нове обмеження")
    fill(activity, data)
    save(db)
    return {"id": activity.id}


@router.delete("/activities/{activity_id}", status_code=204)
def delete_activity(activity_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    activity = own_activity(db, activity_id, user)
    db.delete(activity)  # заявки й сповіщення видалить ON DELETE CASCADE
    db.commit()


@router.post("/activities/{activity_id}/complete")
def complete_activity(activity_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    activity = own_activity(db, activity_id, user)
    if activity.starts_at > now():
        raise HTTPException(409, "Завершити можна лише після початку")
    activity.status = "completed"
    # Заявки без рішення більше не актуальні.
    for request in db.scalars(select(JoinRequest).where(
            JoinRequest.activity_id == activity_id, JoinRequest.status == "pending")):
        request.status = "cancelled"
        request.decided_at = now()
    db.commit()
    return {"status": activity.status}


@router.get("/my/activities")
def my_activities(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Мої активності: ті, що я організовую, і ті, куди я подав заявку."""
    hosting = db.execute(activity_query().where(Activity.host_id == user.id)
                         .order_by(Activity.starts_at.desc())).all()
    joined = db.execute(
        activity_query().add_columns(JoinRequest.status.label("my_status"))
        .join(JoinRequest, JoinRequest.activity_id == Activity.id)
        .where(JoinRequest.user_id == user.id, JoinRequest.status.in_(("pending", "accepted")))
        .order_by(Activity.starts_at.desc())
    ).all()
    return {
        "hosting": [card(row, "host") for row in hosting],
        "joined": [card(row, row.my_status) for row in joined],
    }
