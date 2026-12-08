"""Друзі: запит, прийняття, видалення.

Пара друзів зберігається одним рядком: (менший id, більший id).
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import and_, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Friendship, Notification, User
from ..schemas import FriendIn, age
from ..security import current_user

router = APIRouter(prefix="/api/friends", tags=["Друзі"])


def pair(a: int, b: int) -> tuple[int, int]:
    return (a, b) if a < b else (b, a)


def find_friendship(db: Session, a: int, b: int) -> Friendship | None:
    return db.get(Friendship, pair(a, b))


def friendship_status(db: Session, me: int, other: int) -> str:
    """none | friends | incoming (мені надіслали запит) | outgoing (я надіслав) | self."""
    if me == other:
        return "self"
    friendship = find_friendship(db, me, other)
    if friendship is None:
        return "none"
    if friendship.status == "accepted":
        return "friends"
    return "outgoing" if friendship.requested_by == me else "incoming"


def are_friends(db: Session, a: int, b: int) -> bool:
    return friendship_status(db, a, b) == "friends"


def friend_ids(db: Session, me: int) -> set[int]:
    """id усіх моїх друзів одним запитом."""
    rows = db.execute(select(Friendship.user_low_id, Friendship.user_high_id).where(
        Friendship.status == "accepted", or_(Friendship.user_low_id == me, Friendship.user_high_id == me)))
    return {high if low == me else low for low, high in rows}


def short_card(user: User) -> dict:
    return {
        "id": user.id,
        "name": user.name,
        "age": age(user.birth_date),
        "district_id": user.district_id,
        "has_avatar": user.avatar_file is not None,
    }


@router.get("")
def list_friends(me: User = Depends(current_user), db: Session = Depends(get_db)):
    # Один запит: мої пари дружби разом з даними «іншої» людини з пари.
    other_is_high = and_(Friendship.user_low_id == me.id, User.id == Friendship.user_high_id)
    other_is_low = and_(Friendship.user_high_id == me.id, User.id == Friendship.user_low_id)
    rows = db.execute(
        select(Friendship, User)
        .join(User, or_(other_is_high, other_is_low))
        .where(User.is_blocked.is_(False))
        .order_by(User.name)
    )
    result = {"friends": [], "incoming": [], "outgoing": []}
    for friendship, other in rows:
        if friendship.status == "accepted":
            group = "friends"
        elif friendship.requested_by == me.id:
            group = "outgoing"
        else:
            group = "incoming"
        result[group].append(short_card(other))
    return result


@router.post("", status_code=201)
def send_request(data: FriendIn, me: User = Depends(current_user), db: Session = Depends(get_db)):
    other = db.get(User, data.user_id)
    if other is None or other.is_blocked or other.id == me.id:
        raise HTTPException(404, "Людину не знайдено")
    low, high = pair(me.id, other.id)
    db.add(Friendship(user_low_id=low, user_high_id=high, requested_by=me.id))
    db.add(Notification(user_id=other.id, kind="friend_request", actor_id=me.id))
    try:
        db.commit()
    except IntegrityError:  # первинний ключ пари вже існує
        db.rollback()
        raise HTTPException(409, "Запит уже надіслано або ви вже друзі")
    return {"status": "outgoing"}


@router.post("/{user_id}/accept")
def accept_request(user_id: int, me: User = Depends(current_user), db: Session = Depends(get_db)):
    # Умовне атомарне оновлення: рядок зміниться, лише якщо запит досі чекає і його надіслала
    # інша людина. Якщо два запити «Прийняти» прийдуть одночасно, другий UPDATE дочекається
    # першого, побачить status = 'accepted' і не змінить жодного рядка — сповіщення не задвоїться.
    low, high = pair(me.id, user_id)
    accepted = db.execute(
        update(Friendship)
        .where(Friendship.user_low_id == low, Friendship.user_high_id == high,
               Friendship.status == "pending", Friendship.requested_by != me.id)
        .values(status="accepted")
    )
    if accepted.rowcount == 0:
        raise HTTPException(404, "Запиту в друзі немає")
    db.add(Notification(user_id=user_id, kind="friend_accepted", actor_id=me.id))
    db.commit()
    return {"status": "friends"}


@router.delete("/{user_id}", status_code=204)
def remove_friend(user_id: int, me: User = Depends(current_user), db: Session = Depends(get_db)):
    """Відхилити запит, скасувати власний запит або видалити з друзів."""
    friendship = find_friendship(db, me.id, user_id)
    if friendship is None:
        raise HTTPException(404, "Зв'язку немає")
    db.delete(friendship)
    db.commit()
