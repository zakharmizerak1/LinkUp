"""HTTP adapters for social commands and authenticated profile reads."""
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query
from pydantic import BaseModel, Field
from sqlalchemy import and_, case, func, or_, select

from . import security
from .api_errors import ApiError
from .database import get_db, utc_isoformat, utc_now
from .models import Activity, User, goals, user_interests, user_profiles
from .notifications import notify
from .people_search import PeopleSearch, search_people, visible_profile
from .profiles import ProfilePreferences, ProfileUpdate, ProfileValidationError, read_profile, save_profile
from .social import (SocialError, _lock_pair, block_user, change_friendship,
                     set_activity_invitation, set_favorite, unblock_user)
from .social_schema import activity_invitations, direct_conversations, direct_messages, friendships
from .social_search import Page, list_blocks, list_favorites, list_friendships, recommend_people
from .social_visibility import direct_contact_allowed, visible_profile_ids, without_block


Identifier = Annotated[int, Path(gt=0, le=2147483647)]


ActivityFormat = Literal["offline", "online", "mixed"]


class PreferencesInput(ProfilePreferences):
    activity_format: ActivityFormat | None = None


class ProfileInput(ProfileUpdate):
    gender: Literal["female", "male", "other"] | None = None
    preferences: PreferencesInput = Field(default_factory=PreferencesInput)


class PeopleSearchInput(PeopleSearch):
    activity_format: ActivityFormat | None = None
    # FR-025: мінімальний відсоток збігу видимих інтересів (100 × Жаккар).
    min_match: int | None = Field(default=None, ge=1, le=100)


class Target(BaseModel):
    user_id: int = Field(gt=0, le=2147483647)


class FriendshipDecision(BaseModel):
    action: Literal["accept", "reject", "withdraw"]


class DirectMessage(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


def _translate(exc):
    code = str(exc)
    status, message = {
        "not_found": (404, "Ресурс не знайдено"),
        "conflict": (409, "Операція недоступна в поточному стані"),
        "self_action": (422, "Дія щодо власного акаунта недоступна"),
    }[code]
    return ApiError(status, code, message)


def _mutate(db, operation, *args):
    try:
        result = operation(db, *args)
        db.commit()
        return result
    except SocialError as exc:
        db.rollback()
        raise _translate(exc) from exc


def _find_pair(db, user_id, chat_id):
    chat = direct_conversations.c
    pair = db.execute(select(chat.low_id, chat.high_id).where(
        chat.id == chat_id, or_(chat.low_id == user_id, chat.high_id == user_id),
    )).one_or_none()
    if pair is None:
        raise SocialError("not_found")
    other = pair.high_id if pair.low_id == user_id else pair.low_id
    _lock_pair(db, user_id, other)
    if not db.scalar(select(direct_contact_allowed(user_id, other))):
        raise SocialError("not_found")
    return other


def _request_friendship(db, user_id, other):
    _lock_pair(db, user_id, other)
    if db.scalar(select(User.id).where(User.id == other, User.id.in_(visible_profile_ids(user_id)))) is None:
        raise SocialError("not_found")
    return change_friendship(db, user_id, other, "request")


def _open_chat(db, user_id, other):
    pair = _lock_pair(db, user_id, other)
    if not db.scalar(select(direct_contact_allowed(user_id, other))):
        raise SocialError("not_found")
    chat = direct_conversations.c
    chat_id = db.scalar(select(chat.id).where(chat.low_id == pair["low_id"], chat.high_id == pair["high_id"]))
    if chat_id is None:
        chat_id = db.scalar(direct_conversations.insert().values(
            **pair, created_at=utc_now(),
        ).returning(chat.id))
    return {"conversation_id": chat_id, "user_id": other}


def _send_direct(db, user_id, conversation_id, body):
    other = _find_pair(db, user_id, conversation_id)
    now = utc_now()
    message_id = db.scalar(direct_messages.insert().values(
        conversation_id=conversation_id, sender_id=user_id, body=body, created_at=now,
    ).returning(direct_messages.c.id))
    notify(db, "direct_message", user_id, [other], direct_message_id=message_id)
    name = db.scalar(select(User.name).where(User.id == user_id))
    return {"id": message_id, "body": body, "created_at": utc_isoformat(now),
            "sender": {"id": user_id, "name": name}}


def _message_projection(row):
    return {"id": row.id, "body": row.body, "created_at": utc_isoformat(row.created_at),
            "sender": {"id": row.sender_id, "name": row.name}}


def match_at_least(viewer_id: int, percent: int):
    """FR-025/FR-028: ID людей, у яких 100 × |A ∩ B| / |A ∪ B| ≥ percent за видимими інтересами.

    Інтереси іншої людини враховуються лише з прапорцем `show_interests`; власні — завжди.
    |A ∪ B| = |A| + |B| − |A ∩ B|, тож достатньо двох агрегатів без самозʼєднання множин.
    """
    ui = user_interests.c
    mine = select(ui.interest_id).where(ui.user_id == viewer_id)
    mine_count = select(func.count()).select_from(mine.subquery()).scalar_subquery()
    shared = func.sum(case((ui.interest_id.in_(mine), 1), else_=0))
    total = func.count()
    return select(ui.user_id).join(user_profiles, user_profiles.c.user_id == ui.user_id).where(
        user_profiles.c.show_interests.is_(True), ui.user_id != viewer_id,
    ).group_by(ui.user_id).having(100 * shared >= percent * (total + mine_count - shared))


def social_router(authenticated):
    router = APIRouter(prefix="/api")
    auth = Depends(authenticated)
    database = Depends(get_db)

    @router.get("/me/profile")
    def my_profile(user=auth, db=database):
        return read_profile(db, user.id)

    def social_write(db, user, operation, *args):
        security.enforce(db, "decision_hour", str(user.id))
        return _mutate(db, operation, user.id, *args)

    def persist(data, user, db, complete):
        security.enforce(db, "profile_update_hour", str(user.id))
        try:
            save_profile(db, user.id, data, complete=complete)
            db.commit()
        except ProfileValidationError as exc:
            db.rollback()
            raise ApiError(422, "validation_error", "Перевір поля форми", {exc.field: str(exc)}) from exc
        return read_profile(db, user.id)

    @router.put("/me/profile")
    def update_profile(data: ProfileInput, user=auth, db=database):
        return persist(data, user, db, False)

    @router.put("/me/onboarding")
    def onboarding(data: ProfileInput, user=auth, db=database):
        return persist(data, user, db, True)

    @router.get("/goals")
    def list_goals(db=database):
        return [dict(row) for row in db.execute(select(goals).order_by(goals.c.name, goals.c.id)).mappings()]

    @router.get("/users")
    def people(criteria: PeopleSearchInput = Query(), user=auth, db=database):
        security.enforce(db, "search", f"user:{user.id}")
        allowed = match_at_least(user.id, criteria.min_match) if criteria.min_match else None
        return search_people(db, user.id, criteria, allowed_user_ids=allowed)

    @router.get("/users/{user_id}")
    def profile(user_id: Identifier, user=auth, db=database):
        card = visible_profile(db, user.id, user_id)
        if card is None:
            raise ApiError(404, "not_found", "Користувача не знайдено")
        from .engagement_api import rating_summary
        return card | rating_summary(db, user.id, user_id)

    @router.get("/recommendations/users")
    def recommendations(page: Page = Query(), user=auth, db=database):
        security.enforce(db, "search", f"user:{user.id}")
        return recommend_people(db, user.id, page)

    @router.get("/me/blocks")
    def blocks(page: Page = Query(), user=auth, db=database):
        return list_blocks(db, user.id, page)

    @router.put("/me/blocks/{user_id}", status_code=204)
    def block(user_id: Identifier, user=auth, db=database):
        social_write(db, user, block_user, user_id)

    @router.delete("/me/blocks/{user_id}", status_code=204)
    def unblock(user_id: Identifier, user=auth, db=database):
        social_write(db, user, unblock_user, user_id)

    @router.get("/friendships")
    def friends(page: Page = Query(), user=auth, db=database):
        return list_friendships(db, user.id, page)

    @router.post("/friendships")
    def friend_request(data: Target, user=auth, db=database):
        return {"status": social_write(db, user, _request_friendship, data.user_id)}

    @router.patch("/friendships/{user_id}")
    def friend_decision(user_id: Identifier, data: FriendshipDecision, user=auth, db=database):
        return {"status": social_write(db, user, change_friendship, user_id, data.action)}

    @router.delete("/friendships/{user_id}", status_code=204)
    def unfriend(user_id: Identifier, user=auth, db=database):
        social_write(db, user, change_friendship, user_id, "remove")

    @router.get("/me/favorites")
    def favorite_list(page: Page = Query(), user=auth, db=database):
        return list_favorites(db, user.id, page)

    @router.put("/me/favorites/{activity_id}", status_code=204)
    def add_favorite(activity_id: Identifier, user=auth, db=database):
        social_write(db, user, set_favorite, activity_id, True)

    @router.delete("/me/favorites/{activity_id}", status_code=204)
    def remove_favorite(activity_id: Identifier, user=auth, db=database):
        social_write(db, user, set_favorite, activity_id, False)

    @router.get("/activities/{activity_id}/invitations")
    def invite_list(activity_id: Identifier, page: Page = Query(), user=auth, db=database):
        ownership = (Activity.id == activity_id, Activity.host_id == user.id)
        if db.scalar(select(Activity.id).where(*ownership)) is None:
            raise ApiError(404, "not_found", "Активність не знайдено")
        invite = activity_invitations.c
        query = select(invite.invitee_id.label("user_id"), invite.created_at).join(
            Activity, Activity.id == invite.activity_id,
        ).where(
            *ownership, invite.revoked_at.is_(None), without_block(user.id, invite.invitee_id),
        ).order_by(invite.invitee_id).offset(page.offset).limit(page.limit + 1)
        rows = db.execute(query).all()
        return {"items": [{"user_id": row.user_id, "created_at": utc_isoformat(row.created_at)}
                          for row in rows[:page.limit]],
                "next_offset": page.offset + page.limit if len(rows) > page.limit else None}

    @router.put("/activities/{activity_id}/invitations/{user_id}", status_code=204)
    def invite(activity_id: Identifier, user_id: Identifier, user=auth, db=database):
        social_write(db, user, set_activity_invitation, user_id, activity_id, True)

    @router.delete("/activities/{activity_id}/invitations/{user_id}", status_code=204)
    def revoke(activity_id: Identifier, user_id: Identifier, user=auth, db=database):
        social_write(db, user, set_activity_invitation, user_id, activity_id, False)

    @router.get("/chats/direct")
    def direct_list(page: Page = Query(), user=auth, db=database):
        chat = direct_conversations.c
        friend = friendships.c
        other = case((chat.low_id == user.id, chat.high_id), else_=chat.low_id)
        query = select(chat.id.label("conversation_id"), other.label("user_id"), User.name).join(
            friendships, and_(chat.low_id == friend.low_id, chat.high_id == friend.high_id),
        ).join(User, User.id == other).where(
            or_(chat.low_id == user.id, chat.high_id == user.id), friend.status == "accepted",
            without_block(user.id, other),
        ).order_by(chat.created_at.desc(), chat.id.desc())
        rows = db.execute(query.offset(page.offset).limit(page.limit + 1)).mappings().all()
        return {"items": [dict(row) for row in rows[:page.limit]],
                "next_offset": page.offset + page.limit if len(rows) > page.limit else None}

    @router.post("/chats/direct")
    def direct_chat(data: Target, user=auth, db=database):
        return social_write(db, user, _open_chat, data.user_id)

    @router.get("/chats/direct/{conversation_id}/messages")
    def direct_read(conversation_id: Identifier, limit: int = Query(default=100, ge=1, le=200), user=auth, db=database):
        try:
            _find_pair(db, user.id, conversation_id)
        except SocialError as exc:
            raise _translate(exc) from exc
        msg = direct_messages.c
        rows = db.execute(select(direct_messages, User.name).join(User, User.id == msg.sender_id).where(
            msg.conversation_id == conversation_id,
        ).order_by(msg.created_at.desc(), msg.id.desc()).limit(limit)).all()
        return [_message_projection(row) for row in reversed(rows)]

    @router.post("/chats/direct/{conversation_id}/messages", status_code=201)
    def direct_send(conversation_id: Identifier, data: DirectMessage, user=auth, db=database):
        security.enforce(db, "message_minute", str(user.id))
        security.enforce(db, "message_day", str(user.id))
        body = data.body.strip()
        if not body:
            raise ApiError(422, "validation_error", "Повідомлення не може бути порожнім", {"body": "Потрібен текст"})
        return _mutate(db, _send_direct, user.id, conversation_id, body)

    return router
