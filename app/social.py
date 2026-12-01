"""Internal commands. The caller owns commit and rollback."""
from fastapi import HTTPException
from sqlalchemy import and_, insert, or_, select, update
from sqlalchemy.orm import Session

from .database import utc_now
from .notifications import notify
from .models import Activity, JoinRequest, User
from .participation import lock_activity
from .social_schema import activity_invitations, blocked_users, favorites, friendships
from .social_visibility import visible_activity, without_block


class SocialError(ValueError):
    """Stable internal error code for future HTTP adapters."""


def _lock_users(db: Session, *user_ids: int) -> None:
    ids = sorted(set(user_ids))
    if db.get_bind().dialect.name == "sqlite":
        # Obtain SQLite's writer lock before inspecting social state.
        db.execute(update(User).where(User.id == ids[0]).values(id=User.id))
    locked = db.scalars(select(User.id).where(User.id.in_(ids)).order_by(User.id).with_for_update(key_share=True)).all()
    if locked != ids:
        raise SocialError("not_found")


def _lock_pair(db: Session, actor_id: int, other_id: int):
    if actor_id == other_id:
        raise SocialError("self_action")
    _lock_users(db, actor_id, other_id)
    low_id, high_id = sorted((actor_id, other_id))
    return {"low_id": low_id, "high_id": high_id}


def _key(table, values):
    return and_(*(table.c[name] == value for name, value in values.items()))


def _unblocked(db, actor_id, other_id):
    if not db.scalar(select(without_block(actor_id, other_id))):
        raise SocialError("not_found")


def _get_locked_activity(db, activity_id):
    try:
        return lock_activity(db, activity_id)
    except HTTPException as exc:
        if exc.status_code != 404:
            raise
        raise SocialError("not_found") from exc


def block_user(db: Session, actor_id: int, other_id: int) -> None:
    pair = _lock_pair(db, actor_id, other_id)
    direction = {"blocker_id": actor_id, "blocked_id": other_id}
    now = utc_now()
    if db.scalar(select(1).select_from(blocked_users).where(_key(blocked_users, direction))) is None:
        db.execute(insert(blocked_users).values(**direction, created_at=now))

    db.execute(friendships.update().where(
        _key(friendships, pair), friendships.c.status.in_(("pending", "accepted")),
    ).values(status="blocked", updated_at=now))

    pending = and_(JoinRequest.status == "pending", JoinRequest.ended_at.is_(None))
    invite = activity_invitations.c
    sides = ((actor_id, other_id), (other_id, actor_id))
    activity_ids = db.scalars(select(Activity.id).where(or_(*(
        and_(Activity.host_id == host_id, or_(
            select(1).where(JoinRequest.activity_id == Activity.id,
                            JoinRequest.user_id == member_id, pending).exists(),
            select(1).where(invite.activity_id == Activity.id, invite.invitee_id == member_id,
                            invite.revoked_at.is_(None)).exists(),
        )) for host_id, member_id in sides
    ))).order_by(Activity.id)).all()
    for activity_id in activity_ids:
        try:
            activity = _get_locked_activity(db, activity_id)
        except SocialError:
            continue
        member_id = other_id if activity.host_id == actor_id else actor_id
        db.execute(update(JoinRequest).where(
            JoinRequest.activity_id == activity_id, JoinRequest.user_id == member_id, pending,
        ).values(ended_at=now, end_reason="closed"))
        db.execute(activity_invitations.update().where(
            invite.activity_id == activity_id, invite.invitee_id == member_id, invite.revoked_at.is_(None),
        ).values(revoked_at=now))


def unblock_user(db: Session, actor_id: int, other_id: int) -> None:
    _lock_pair(db, actor_id, other_id)
    db.execute(blocked_users.delete().where(
        blocked_users.c.blocker_id == actor_id, blocked_users.c.blocked_id == other_id,
    ))


def change_friendship(db: Session, actor_id: int, other_id: int, action: str) -> str:
    pair = _lock_pair(db, actor_id, other_id)
    _unblocked(db, actor_id, other_id)
    key = _key(friendships, pair)
    row = db.execute(select(friendships).where(key)).mappings().one_or_none()
    status = row["status"] if row else None
    requester = row["requested_by"] if row else None
    if action == "request":
        if status == "pending" and requester == actor_id:
            return status
        if status in ("pending", "accepted"):
            raise SocialError("conflict")
        values = dict(status="pending", requested_by=actor_id, updated_at=utc_now())
        db.execute(friendships.update().where(key).values(**values) if row else
                   insert(friendships).values(**pair, **values))
        notify(db, "friend_requested", actor_id, [other_id])
        return "pending"

    transitions = {
        "accept": ("pending", requester == other_id, "accepted"),
        "reject": ("pending", requester == other_id, "rejected"),
        "withdraw": ("pending", requester == actor_id, "withdrawn"),
        "remove": ("accepted", True, "removed"),
    }
    if action not in transitions:
        raise SocialError("invalid_action")
    required, authorized, result = transitions[action]
    if status != required or not authorized:
        raise SocialError("conflict")
    db.execute(friendships.update().where(key).values(status=result, updated_at=utc_now()))
    if result in {"accepted", "rejected"}:
        notify(db, f"friend_{result}", actor_id, [other_id])
    return result


def set_favorite(db: Session, actor_id: int, activity_id: int, enabled: bool) -> None:
    _lock_users(db, actor_id)
    values = {"user_id": actor_id, "activity_id": activity_id}
    key = _key(favorites, values)
    if not enabled:
        db.execute(favorites.delete().where(key))
        return

    # Serialize with block writes (which lock both users) and activity updates.
    activity = _get_locked_activity(db, activity_id)
    if db.scalar(select(Activity.id).where(Activity.id == activity.id, visible_activity(actor_id))) is None:
        raise SocialError("not_found")
    if db.scalar(select(1).select_from(favorites).where(key)) is None:
        db.execute(insert(favorites).values(**values, created_at=utc_now()))


def set_activity_invitation(db: Session, host_id: int, invitee_id: int, activity_id: int,
                            enabled: bool) -> None:
    _lock_pair(db, host_id, invitee_id)
    activity = _get_locked_activity(db, activity_id)
    if activity.host_id != host_id:
        raise SocialError("not_found")
    if enabled:
        _unblocked(db, host_id, invitee_id)
        if activity.moderation_hidden or activity.status != "open" or activity.starts_at <= utc_now():
            raise SocialError("conflict")
    values = {"activity_id": activity_id, "invitee_id": invitee_id}
    key = _key(activity_invitations, values)
    row = db.execute(select(activity_invitations).where(key)).mappings().one_or_none()
    if enabled and row is None:
        db.execute(insert(activity_invitations).values(**values, created_at=utc_now()))
        notify(db, "invited", host_id, [invitee_id], activity_id=activity_id)
    elif row is not None and enabled == (row["revoked_at"] is not None):
        values = {"revoked_at": None, "created_at": utc_now()} if enabled else {"revoked_at": utc_now()}
        db.execute(activity_invitations.update().where(key).values(**values))
        if enabled:
            notify(db, "invited", host_id, [invitee_id], activity_id=activity_id)
