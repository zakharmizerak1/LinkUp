"""Заявки на участь: подати, скасувати, переглянути (організатор), прийняти або відхилити.

Сповіщення про заявки створює тригер notify_on_request у базі даних, тому тут їх немає.
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Activity, JoinRequest, User
from ..schemas import DecisionIn, JoinIn, age
from ..security import current_user, now
from .activities import capacity

router = APIRouter(prefix="/api", tags=["Заявки"])


def lock_activity(db: Session, activity_id: int) -> Activity:
    """Блокує рядок активності до кінця транзакції.

    Якщо дві транзакції одночасно приймають заявки на одну активність, друга чекає,
    поки перша завершиться, і вже тоді рахує вільні місця. Так останнє місце не віддадуть двічі.
    """
    activity = db.scalar(select(Activity).where(Activity.id == activity_id).with_for_update())
    if activity is None:
        raise HTTPException(404, "Активність не знайдено")
    return activity


def require_open(activity: Activity) -> None:
    if activity.status != "open" or activity.starts_at <= now():
        raise HTTPException(409, "Активність уже почалась або завершена")


def has_free_place(db: Session, activity: Activity) -> bool:
    # Рахуємо вже після lock_activity, тому інша транзакція не змінить результат до нашого COMMIT.
    return capacity(db, activity.id).free_places > 0


@router.post("/activities/{activity_id}/requests", status_code=201)
def apply(activity_id: int, data: JoinIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    activity = lock_activity(db, activity_id)
    require_open(activity)
    if activity.host_id == user.id:
        raise HTTPException(409, "Організатор не подає заявку на власну активність")
    if not has_free_place(db, activity):
        raise HTTPException(409, "Вільних місць немає")

    request = db.scalar(select(JoinRequest).where(
        JoinRequest.activity_id == activity_id, JoinRequest.user_id == user.id))
    if request is None:
        request = JoinRequest(activity_id=activity_id, user_id=user.id, message=data.message)
        db.add(request)
    elif request.status == "cancelled":
        # Повторна заявка після скасування: той самий рядок знову стає pending.
        request.status = "pending"
        request.message = data.message
        request.decided_at = None
    elif request.status == "rejected":
        raise HTTPException(409, "Організатор уже відхилив цю заявку")
    else:
        raise HTTPException(409, "Заявку вже подано")
    try:
        db.commit()
    except IntegrityError:  # UNIQUE(activity_id, user_id): заявку подали двічі одночасно
        db.rollback()
        raise HTTPException(409, "Заявку вже подано")
    return {"id": request.id, "status": request.status}


@router.delete("/activities/{activity_id}/requests/mine", status_code=204)
def cancel(activity_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Учасник сам скасовує заявку або відмовляється від участі."""
    activity = lock_activity(db, activity_id)
    require_open(activity)
    request = db.scalar(select(JoinRequest).where(
        JoinRequest.activity_id == activity_id, JoinRequest.user_id == user.id,
        JoinRequest.status.in_(("pending", "accepted"))))
    if request is None:
        raise HTTPException(404, "Активної заявки немає")
    request.status = "cancelled"
    request.decided_at = now()
    db.commit()


@router.get("/activities/{activity_id}/requests")
def list_requests(activity_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Заявки на активність. Бачить лише організатор."""
    activity = db.get(Activity, activity_id)
    if activity is None:
        raise HTTPException(404, "Активність не знайдено")
    if activity.host_id != user.id:
        raise HTTPException(403, "Заявки бачить лише організатор")
    rows = db.execute(
        select(JoinRequest, User)
        .join(User, User.id == JoinRequest.user_id)
        .where(JoinRequest.activity_id == activity_id, JoinRequest.status.in_(("pending", "accepted")))
        .order_by(JoinRequest.created_at)
    )
    return [
        {
            "id": request.id,
            "status": request.status,
            "message": request.message,
            "created_at": request.created_at.isoformat(),
            "user": {"id": person.id, "name": person.name, "age": age(person.birth_date),
                     "has_avatar": person.avatar_file is not None},
        }
        for request, person in rows
    ]


@router.patch("/requests/{request_id}")
def decide(request_id: int, data: DecisionIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Організатор приймає або відхиляє заявку. Уся перевірка — в одній транзакції."""
    request = db.get(JoinRequest, request_id)
    if request is None:
        raise HTTPException(404, "Заявку не знайдено")
    activity = lock_activity(db, request.activity_id)
    if activity.host_id != user.id:
        raise HTTPException(403, "Вирішує лише організатор")
    db.refresh(request)  # після блокування читаємо актуальний стан заявки
    if request.status != "pending":
        raise HTTPException(409, "Заявку вже розглянуто")
    require_open(activity)
    if data.status == "accepted" and not has_free_place(db, activity):
        raise HTTPException(409, "Вільних місць немає")
    request.status = data.status
    request.decided_at = now()
    db.commit()
    return {"id": request.id, "status": request.status}
