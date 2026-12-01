"""Notification delivery and unread state. Mutations share the caller's transaction."""
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from .api_errors import ApiError
from .database import utc_now
from .engagement_schema import (direct_read_states, group_read_states, notification_events,
                                notifications, reviews)
from .models import Activity, Conversation, JoinRequest, Message, User
from .participation import active_participation
from .social_schema import activity_invitations, direct_conversations, direct_messages, friendships
from .social_visibility import group_chat_allowed, visible_activity, without_block


OPERATIONAL = ("activity_updated", "activity_cancelled", "activity_completed", "member_removed")


def notify(db, kind, actor_id, recipients, **source):
    targets = select(User.id).where(User.id.in_(set(recipients) - {actor_id}))
    if kind not in OPERATIONAL:
        targets = targets.where(without_block(actor_id, User.id))
    recipients = db.scalars(targets.order_by(User.id)).all()
    if not recipients:
        return
    event_id = db.scalar(notification_events.insert().values(
        kind=kind, actor_id=actor_id, created_at=utc_now(), **source,
    ).returning(notification_events.c.id))
    db.execute(notifications.insert(), [
        {"event_id": event_id, "recipient_id": recipient_id} for recipient_id in recipients
    ])


def activity_members(db, activity_id, *, pending=False):
    members = active_participation()
    if pending:
        members = or_(members, and_(JoinRequest.status == "pending", JoinRequest.ended_at.is_(None)))
    return list(db.scalars(select(JoinRequest.user_id).where(
        JoinRequest.activity_id == activity_id, members,
    )))


def group_message_access(viewer_id):
    return select(1).select_from(Conversation).join(
        Activity, Activity.id == Conversation.activity_id,
    ).where(Conversation.id == Message.conversation_id, group_chat_allowed(viewer_id)).exists()


def direct_message_access(viewer_id):
    chat, pair = direct_conversations.c, friendships.c
    other = case((chat.low_id == viewer_id, chat.high_id), else_=chat.low_id)
    return select(1).select_from(direct_conversations).join(
        friendships, and_(pair.low_id == chat.low_id, pair.high_id == chat.high_id),
    ).where(
        chat.id == direct_messages.c.conversation_id,
        or_(chat.low_id == viewer_id, chat.high_id == viewer_id),
        pair.status == "accepted", without_block(viewer_id, other),
    ).exists()


def inbox(viewer_id, unread=False):
    event = notification_events.c
    delivery = notifications.c
    # Cancellation can remove detail access. Active participants still receive the
    # event when activity visibility permits; no title or coordinates are stored here.
    activity_ok = select(1).where(Activity.id == event.activity_id, visible_activity(viewer_id)).exists()
    group_ok = select(1).where(Message.id == event.group_message_id, group_message_access(viewer_id)).exists()
    direct_ok = select(1).where(
        direct_messages.c.id == event.direct_message_id, direct_message_access(viewer_id),
    ).exists()
    review_ok = select(1).select_from(reviews).join(Activity, Activity.id == reviews.c.activity_id).where(
        reviews.c.id == event.review_id, reviews.c.subject_id == viewer_id,
        reviews.c.hidden_at.is_(None), visible_activity(viewer_id),
    ).exists()
    can_see_actor = without_block(viewer_id, event.actor_id)
    invite = activity_invitations.c
    invited = select(1).where(
        invite.activity_id == event.activity_id, invite.invitee_id == viewer_id,
        invite.revoked_at.is_(None), invite.created_at <= event.created_at,
    ).exists()
    stmt = select(event.id.label("event_id"), event.kind,
                  case((can_see_actor, event.actor_id)).label("actor_id"),
                  case((activity_ok, event.activity_id)).label("activity_id"),
                  event.group_message_id, event.direct_message_id, event.review_id,
                  case(
                      (event.group_message_id.is_not(None), select(Message.conversation_id)
                       .where(Message.id == event.group_message_id).scalar_subquery()),
                      (event.direct_message_id.is_not(None), select(direct_messages.c.conversation_id)
                       .where(direct_messages.c.id == event.direct_message_id).scalar_subquery()),
                  ).label("conversation_id"),
                  event.created_at, delivery.read_at).join(
        notifications, delivery.event_id == event.id,
    ).where(
        delivery.recipient_id == viewer_id,
        or_(can_see_actor, event.kind.in_(OPERATIONAL)),
        or_(event.kind != "invited", invited),
        or_(event.kind.in_(OPERATIONAL + ("friend_requested", "friend_accepted", "friend_rejected")),
            and_(event.activity_id.is_not(None), activity_ok),
            and_(event.group_message_id.is_not(None), group_ok),
            and_(event.direct_message_id.is_not(None), direct_ok),
            and_(event.review_id.is_not(None), review_ok)),
    )
    return stmt.where(delivery.read_at.is_(None)) if unread else stmt


def mark_notification(db, viewer_id, event_id):
    if db.scalar(select(inbox(viewer_id).where(notification_events.c.id == event_id).exists())) is not True:
        raise ApiError(404, "not_found", "Сповіщення не знайдено")
    db.execute(notifications.update().where(
        notifications.c.event_id == event_id, notifications.c.recipient_id == viewer_id,
        notifications.c.read_at.is_(None),
    ).values(read_at=utc_now()))


def _read_parts(kind, viewer_id):
    if kind == "group":
        return Message.__table__.c, group_read_states, group_message_access(viewer_id)
    return direct_messages.c, direct_read_states, direct_message_access(viewer_id)


def unread_messages(db, viewer_id, kind):
    message, state, allowed = _read_parts(kind, viewer_id)
    return db.scalar(select(func.count()).select_from(message.id.table.outerjoin(
        state, and_(state.c.conversation_id == message.conversation_id, state.c.user_id == viewer_id),
    )).where(
        allowed, message.sender_id != viewer_id, without_block(viewer_id, message.sender_id),
        message.id > func.coalesce(state.c.last_read_id, 0),
    ))


def mark_messages(db, viewer_id, kind, chat_id, through_id):
    message, state, allowed = _read_parts(kind, viewer_id)
    if db.scalar(select(message.id).where(
        message.id == through_id, message.conversation_id == chat_id, allowed,
        without_block(viewer_id, message.sender_id),
    )) is None:
        raise ApiError(404, "not_found", "Повідомлення не знайдено")
    insert = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    stmt = insert(state).values(user_id=viewer_id, conversation_id=chat_id, last_read_id=through_id)
    db.execute(stmt.on_conflict_do_update(
        index_elements=[state.c.user_id, state.c.conversation_id],
        set_={"last_read_id": case((state.c.last_read_id < through_id, through_id), else_=state.c.last_read_id)},
    ))
