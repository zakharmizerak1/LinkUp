"""Сповіщення. Їх створюють тригер notify_on_request (заявки) і роутер друзів."""

from fastapi import APIRouter, Depends
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, aliased

from ..db import get_db
from ..models import Activity, Message, Notification, User
from ..security import current_user, now

router = APIRouter(prefix="/api/notifications", tags=["Сповіщення"])


@router.get("")
def list_notifications(me: User = Depends(current_user), db: Session = Depends(get_db)):
    actor = aliased(User)
    rows = db.execute(
        select(Notification, actor.name, Activity.title)
        .outerjoin(actor, actor.id == Notification.actor_id)
        .outerjoin(Activity, Activity.id == Notification.activity_id)
        .where(Notification.user_id == me.id)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .limit(50)
    )
    return [
        {
            "id": n.id,
            "kind": n.kind,
            "actor": {"id": n.actor_id, "name": actor_name} if n.actor_id else None,
            "activity": {"id": n.activity_id, "title": title} if n.activity_id else None,
            "created_at": n.created_at.isoformat(),
            "read": n.read_at is not None,
        }
        for n, actor_name, title in rows
    ]


@router.post("/read", status_code=204)
def mark_all_read(me: User = Depends(current_user), db: Session = Depends(get_db)):
    db.execute(
        update(Notification)
        .where(Notification.user_id == me.id, Notification.read_at.is_(None))
        .values(read_at=now())
    )
    db.commit()


@router.get("/unread")
def unread_counts(me: User = Depends(current_user), db: Session = Depends(get_db)):
    """Лічильники для значків у меню."""
    notifications = db.scalar(select(func.count()).select_from(Notification).where(
        Notification.user_id == me.id, Notification.read_at.is_(None)))
    messages = db.scalar(select(func.count()).select_from(Message).where(
        Message.recipient_id == me.id, Message.read_at.is_(None)))
    return {"notifications": notifications, "messages": messages}
