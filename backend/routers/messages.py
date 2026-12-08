"""Особисті повідомлення. Писати можна лише друзям; читати — лише власні діалоги."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import and_, case, func, or_, select, update
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Message, User
from ..schemas import MessageIn, ReadUpToIn
from ..security import current_user, now
from .friends import are_friends, friend_ids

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
    """Список діалогів: співрозмовник, останнє повідомлення, кількість непрочитаних.

    Три запити незалежно від кількості діалогів: останні повідомлення разом зі співрозмовником,
    лічильники непрочитаних і список друзів.
    """
    mine = or_(Message.sender_id == me.id, Message.recipient_id == me.id)
    partner_id = case((Message.sender_id == me.id, Message.recipient_id), else_=Message.sender_id)
    # Останнє повідомлення кожного діалогу — максимальний id у групі.
    last_ids = select(func.max(Message.id)).where(mine).group_by(partner_id)
    rows = db.execute(
        select(Message, User)
        .join(User, User.id == partner_id)
        .where(Message.id.in_(last_ids))
        .order_by(Message.id.desc())
    ).all()

    unread = dict(db.execute(
        select(Message.sender_id, func.count())
        .where(Message.recipient_id == me.id, Message.read_at.is_(None))
        .group_by(Message.sender_id)
    ).all())
    friends = friend_ids(db, me.id)

    return [
        {
            "user": {"id": partner.id, "name": partner.name, "has_avatar": partner.avatar_file is not None},
            "last_message": message_json(message),
            "unread": unread.get(partner.id, 0),
            "can_write": partner.id in friends and not partner.is_blocked,
        }
        for message, partner in rows
    ]


@router.get("/{user_id}")
def read_dialog(user_id: int, me: User = Depends(current_user), db: Session = Depends(get_db)):
    """Останні 100 повідомлень діалогу. GET нічого не змінює в БД: прочитання — окремий POST."""
    partner = db.get(User, user_id)
    if partner is None:
        raise HTTPException(404, "Людину не знайдено")
    latest = db.scalars(select(Message).where(between(me.id, user_id)).order_by(Message.id.desc()).limit(100)).all()
    return {
        "user": {"id": partner.id, "name": partner.name, "has_avatar": partner.avatar_file is not None},
        "can_write": are_friends(db, me.id, user_id) and not partner.is_blocked,
        "messages": [message_json(m) for m in reversed(latest)],  # у хронологічному порядку
    }


@router.post("/{user_id}/read", status_code=204)
def mark_read(user_id: int, data: ReadUpToIn, me: User = Depends(current_user), db: Session = Depends(get_db)):
    """Позначає прочитаними вхідні повідомлення від user_id до up_to_id включно.

    Межа up_to_id потрібна, щоб повідомлення, яке прийшло вже після завантаження діалогу
    і якого людина ще не бачила, не стало прочитаним «заднім числом».
    """
    db.execute(
        update(Message)
        .where(Message.sender_id == user_id, Message.recipient_id == me.id,
               Message.id <= data.up_to_id, Message.read_at.is_(None))
        .values(read_at=now())
    )
    db.commit()


@router.post("/{user_id}", status_code=201)
def send_message(user_id: int, data: MessageIn, me: User = Depends(current_user), db: Session = Depends(get_db)):
    partner = db.get(User, user_id)
    if partner is None or partner.is_blocked or not are_friends(db, me.id, user_id):
        raise HTTPException(403, "Писати можна лише друзям")
    message = Message(sender_id=me.id, recipient_id=user_id, body=data.body)
    db.add(message)
    db.commit()
    return message_json(message)
