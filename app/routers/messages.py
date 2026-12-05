"""Особисті повідомлення. Писати можна лише друзям; читати — лише власні діалоги."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import and_, case, func, or_, select, update
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Message, User
from ..schemas import MessageIn
from ..security import current_user, now
from .friends import are_friends

router = APIRouter(prefix="/api/messages", tags=["Повідомлення"])


def message_json(message: Message) -> dict:
    return {
        "id": message.id,
        "sender_id": message.sender_id,
        "body": message.body,
        "created_at": message.created_at.isoformat(),
        "read": message.read_at is not None,
    }


def between(a: int, b: int):
    """Умова «повідомлення з діалогу людей a і b»."""
    return or_(
        and_(Message.sender_id == a, Message.recipient_id == b),
        and_(Message.sender_id == b, Message.recipient_id == a),
    )


@router.get("")
def list_dialogs(me: User = Depends(current_user), db: Session = Depends(get_db)):
    """Список діалогів: співрозмовник, останнє повідомлення, кількість непрочитаних."""
    mine = or_(Message.sender_id == me.id, Message.recipient_id == me.id)
    other_id = case((Message.sender_id == me.id, Message.recipient_id), else_=Message.sender_id)
    # Останнє повідомлення кожного діалогу — максимальний id у групі.
    last_ids = select(func.max(Message.id)).where(mine).group_by(other_id)
    last_messages = db.scalars(select(Message).where(Message.id.in_(last_ids)).order_by(Message.id.desc())).all()

    unread = dict(db.execute(
        select(Message.sender_id, func.count())
        .where(Message.recipient_id == me.id, Message.read_at.is_(None))
        .group_by(Message.sender_id)
    ).all())

    dialogs = []
    for message in last_messages:
        partner_id = message.recipient_id if message.sender_id == me.id else message.sender_id
        partner = db.get(User, partner_id)
        dialogs.append({
            "user": {"id": partner.id, "name": partner.name, "has_avatar": partner.avatar_file is not None},
            "last_message": message_json(message),
            "unread": unread.get(partner_id, 0),
            "can_write": are_friends(db, me.id, partner_id) and not partner.is_blocked,
        })
    return dialogs


@router.get("/{user_id}")
def read_dialog(user_id: int, me: User = Depends(current_user), db: Session = Depends(get_db)):
    partner = db.get(User, user_id)
    if partner is None:
        raise HTTPException(404, "Людину не знайдено")
    # Останні 100 повідомлень у хронологічному порядку.
    latest = db.scalars(select(Message).where(between(me.id, user_id)).order_by(Message.id.desc()).limit(100)).all()
    # Вхідні повідомлення стають прочитаними.
    db.execute(
        update(Message)
        .where(Message.sender_id == user_id, Message.recipient_id == me.id, Message.read_at.is_(None))
        .values(read_at=now())
    )
    db.commit()
    return {
        "user": {"id": partner.id, "name": partner.name, "has_avatar": partner.avatar_file is not None},
        "can_write": are_friends(db, me.id, user_id) and not partner.is_blocked,
        "messages": [message_json(m) for m in reversed(latest)],
    }


@router.post("/{user_id}", status_code=201)
def send_message(user_id: int, data: MessageIn, me: User = Depends(current_user), db: Session = Depends(get_db)):
    partner = db.get(User, user_id)
    if partner is None or partner.is_blocked or not are_friends(db, me.id, user_id):
        raise HTTPException(403, "Писати можна лише друзям")
    message = Message(sender_id=me.id, recipient_id=user_id, body=data.body)
    db.add(message)
    db.commit()
    return message_json(message)
