"""Serialize activity mutations on the same parent row."""

from fastapi import HTTPException
from sqlalchemy import and_, func, select, update
from sqlalchemy.orm import Session

from .database import utc_now
from .models import Activity, JoinRequest


def active_participation():
    return and_(JoinRequest.status == "accepted", JoinRequest.ended_at.is_(None))


def participant_count(db: Session, activity_id: int) -> int:
    count = db.scalar(select(func.count()).select_from(JoinRequest).where(
        JoinRequest.activity_id == activity_id, active_participation()
    ))
    return 1 + count


def lock_activity(db: Session, activity_id: int) -> Activity:
    if db.get_bind().dialect.name == "sqlite":
        # SQLite serializes writers; take the write lock before testing capacity.
        db.execute(update(Activity).where(Activity.id == activity_id).values(id=Activity.id))
    activity = db.scalar(
        select(Activity).where(Activity.id == activity_id)
        .with_for_update().execution_options(populate_existing=True)
    )
    if activity is None:
        raise HTTPException(404, "Активність не знайдено")
    return activity


def require_open(activity: Activity) -> None:
    if activity.status != "open" or activity.starts_at <= utc_now():
        raise HTTPException(409, "Активність закрита для змін участі")


def resolve_request(db: Session, request_id: int, actor_id: int, decision: str) -> JoinRequest:
    if decision not in {"accepted", "rejected", "withdrawn"}:
        raise HTTPException(400, "Недопустиме рішення щодо заявки")
    activity_id = db.scalar(select(JoinRequest.activity_id).where(JoinRequest.id == request_id))
    if activity_id is None:
        raise HTTPException(404, "Заявку не знайдено")
    activity = lock_activity(db, activity_id)
    request = db.get(JoinRequest, request_id, populate_existing=True)
    if request is None:
        raise HTTPException(404, "Заявку не знайдено")
    authorized_actor = request.user_id if decision == "withdrawn" else activity.host_id
    if actor_id != authorized_actor:
        raise HTTPException(403, "Недостатньо прав для рішення щодо заявки")
    require_open(activity)
    if request.effective_status != "pending":
        raise HTTPException(409, "Заявку вже розглянуто")
    if decision == "accepted" and participant_count(db, activity.id) >= activity.max_participants:
        raise HTTPException(409, "Вільних місць немає")
    if decision == "withdrawn":
        request.end_reason, request.ended_at = decision, utc_now()
    else:
        request.status, request.resolved_at = decision, utc_now()
    return request


def finish_activity(db: Session, activity: Activity, status: str) -> None:
    if activity.status != "open":
        raise HTTPException(409, "Активність уже закрита")
    now = utc_now()
    activity.status, activity.closed_at = status, now
    db.execute(update(JoinRequest).where(
        JoinRequest.activity_id == activity.id,
        JoinRequest.status == "pending",
        JoinRequest.ended_at.is_(None),
    ).values(ended_at=now, end_reason="closed"))
