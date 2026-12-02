"""HTTP contract for notifications, reviews, reports and moderation."""
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field, StringConstraints, model_validator
from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from . import security
from .api_errors import ApiError
from .database import get_db, utc_isoformat, utc_now
from .engagement_schema import moderation_decisions, reports, reviews
from .models import Activity, Interest, JoinRequest, User, user_interests
from .notifications import inbox, mark_messages, mark_notification, notify, unread_messages
from .participation import active_participation, lock_activity
from .social import SocialError, _lock_users
from .social_api import Identifier
from .social_search import Page, _page
from .social_visibility import visible_activity, visible_profile_ids, without_block

Id = Annotated[int, Field(gt=0, le=2147483647)]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class ReadNotification(BaseModel):
    read: Literal[True]


class ReadMessages(BaseModel):
    through_id: Id


class ReviewInput(BaseModel):
    subject_id: Id
    rating: int = Field(ge=1, le=5, strict=True)
    body: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] | None = None


class ReportInput(BaseModel):
    target_user_id: Id | None = None
    target_activity_id: Id | None = None
    reason: Reason

    @model_validator(mode="after")
    def exactly_one_target(self):
        if (self.target_user_id is None) == (self.target_activity_id is None):
            raise ValueError("Вибери одну ціль скарги")
        return self


class Decision(BaseModel):
    status: Literal["in_review", "resolved", "dismissed"]
    reason: Reason


class VisibilityDecision(BaseModel):
    hidden: bool
    reason: Reason


def not_found():
    return ApiError(404, "not_found", "Ресурс не знайдено")


def audit(db, actor_id, action, reason, **target):
    db.execute(moderation_decisions.insert().values(
        actor_id=actor_id, action=action, reason=reason, created_at=utc_now(), **target,
    ))


def create_review(db, author_id, activity_id, data: ReviewInput):
    subject = data.subject_id
    if subject == author_id:
        raise ApiError(422, "self_action", "Самооцінювання недоступне")
    try:
        _lock_users(db, author_id, subject)
    except SocialError as exc:
        raise not_found() from exc
    activity = lock_activity(db, activity_id)
    if db.scalar(select(Activity.id).where(
        Activity.id == activity_id, visible_activity(author_id), visible_activity(subject),
        without_block(author_id, subject),
    )) is None:
        raise not_found()
    if activity.status != "completed":
        raise ApiError(409, "review_not_eligible", "Активність ще не завершено")
    members = set(db.scalars(select(JoinRequest.user_id).where(
        JoinRequest.activity_id == activity_id, JoinRequest.user_id.in_((author_id, subject)),
        active_participation(),
    )))
    if not {author_id, subject} <= (members | {activity.host_id}):
        raise ApiError(409, "review_not_eligible", "Відгук доступний після спільної завершеної активності")
    key = (reviews.c.activity_id == activity_id, reviews.c.author_id == author_id,
           reviews.c.subject_id == subject)
    if db.scalar(select(reviews.c.id).where(*key)) is not None:
        raise ApiError(409, "duplicate_review", "Відгук уже залишено")
    row = db.execute(reviews.insert().values(
        activity_id=activity_id, author_id=author_id, subject_id=subject, rating=data.rating,
        body=data.body or None, created_at=utc_now(),
    ).returning(reviews)).mappings().one()
    notify(db, "review_received", author_id, [subject], review_id=row["id"])
    return dict(row)


def visible_reviews(viewer_id, subject_id):
    return select(reviews).join(Activity, Activity.id == reviews.c.activity_id).where(
        reviews.c.subject_id == subject_id, reviews.c.hidden_at.is_(None),
        visible_activity(viewer_id), without_block(viewer_id, reviews.c.author_id),
    )


def rating_summary(db, viewer_id, subject_id):
    visible = visible_reviews(viewer_id, subject_id).subquery()
    row = db.execute(select(func.count(), func.avg(visible.c.rating)).select_from(visible)).one()
    return {"review_count": row[0], "average_rating": float(row[1]) if row[1] is not None else None}


def _may_read_profile(db, viewer_id, subject_id):
    return viewer_id == subject_id or db.scalar(select(User.id).where(
        User.id == subject_id, User.id.in_(visible_profile_ids(viewer_id)),
    )) is not None


def _write_report(db, actor_id, data):
    if data.target_user_id is not None:
        if actor_id == data.target_user_id:
            raise ApiError(422, "self_action", "Скарга на власний акаунт недоступна")
        if not _may_read_profile(db, actor_id, data.target_user_id):
            raise not_found()
    elif db.scalar(select(Activity.id).where(
        Activity.id == data.target_activity_id, visible_activity(actor_id),
    )) is None:
        raise not_found()
    insert = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    row = db.execute(insert(reports).values(
        author_id=actor_id, **data.model_dump(), created_at=utc_now(),
    ).on_conflict_do_nothing().returning(reports)).mappings().one_or_none()
    if row is None:
        raise ApiError(409, "duplicate_report", "Відкрита скарга на цю ціль уже існує")
    return dict(row)


def engagement_router(authenticated, administrator):
    router = APIRouter(prefix="/api")
    auth, admin, database = Depends(authenticated), Depends(administrator), Depends(get_db)

    @router.get("/notifications")
    def notification_list(unread: bool = False, page: Page = Query(), user=auth, db=database):
        return _page(db, inbox(user.id, unread).order_by(text("event_id DESC")), page)

    @router.patch("/notifications/{event_id}", status_code=204)
    def read_notification(event_id: Identifier, _: ReadNotification, user=auth, db=database):
        mark_notification(db, user.id, event_id)
        db.commit()

    @router.get("/me/unread")
    def unread_counts(user=auth, db=database):
        count = db.scalar(select(func.count()).select_from(inbox(user.id, True).subquery()))
        group = unread_messages(db, user.id, "group")
        direct = unread_messages(db, user.id, "direct")
        return {"notifications": count, "messages": group + direct, "group_messages": group, "direct_messages": direct}

    @router.put("/chats/{kind}/{conversation_id}/read", status_code=204)
    def read_chat(kind: Literal["group", "direct"], conversation_id: Identifier,
                  data: ReadMessages, user=auth, db=database):
        mark_messages(db, user.id, kind, conversation_id, data.through_id)
        db.commit()

    @router.post("/activities/{activity_id}/reviews", status_code=201)
    def add_review(activity_id: Identifier, data: ReviewInput, user=auth, db=database):
        security.enforce(db, "decision_hour", str(user.id))
        result = create_review(db, user.id, activity_id, data)
        db.commit()
        return result

    @router.get("/users/{user_id}/reviews")
    def user_reviews(user_id: Identifier, page: Page = Query(), user=auth, db=database):
        if not _may_read_profile(db, user.id, user_id):
            raise not_found()
        return _page(db, visible_reviews(user.id, user_id).order_by(reviews.c.id.desc()), page)

    @router.post("/reports", status_code=201)
    def report(data: ReportInput, user=auth, db=database):
        security.enforce(db, "decision_hour", str(user.id))
        result = _write_report(db, user.id, data)
        db.commit()
        return result

    @router.get("/me/reports")
    def own_reports(page: Page = Query(), user=auth, db=database):
        return _page(db, select(reports).where(reports.c.author_id == user.id).order_by(reports.c.id.desc()), page)

    @router.get("/admin/reports")
    def report_queue(status: Literal["open", "in_review", "resolved", "dismissed"] | None = None,
                     page: Page = Query(), _=admin, db=database):
        stmt = select(reports).order_by(reports.c.id.desc())
        return _page(db, stmt.where(reports.c.status == status) if status else stmt, page)

    @router.patch("/admin/reports/{report_id}")
    def resolve_report(report_id: Identifier, data: Decision, user=admin, db=database):
        status = db.scalar(reports.update().where(
            reports.c.id == report_id, reports.c.status == ("open" if data.status == "in_review" else "in_review"),
        ).values(status=data.status).returning(reports.c.status))
        if status is None:
            if db.scalar(select(reports.c.id).where(reports.c.id == report_id)) is None:
                raise not_found()
            raise ApiError(409, "conflict", "Скаргу вже розглянуто")
        action = {"in_review": "begin_report_review", "resolved": "resolve_report", "dismissed": "dismiss_report"}
        audit(db, user.id, action[status], data.reason, report_id=report_id)
        db.commit()
        return {"id": report_id, "status": status}

    @router.get("/admin/reviews")
    def review_queue(hidden: bool | None = None, page: Page = Query(), _=admin, db=database):
        stmt = select(reviews).join(Activity, Activity.id == reviews.c.activity_id).where(
            Activity.visibility == "public",
        ).order_by(reviews.c.id.desc())
        if hidden is not None:
            stmt = stmt.where(reviews.c.hidden_at.is_not(None) if hidden else reviews.c.hidden_at.is_(None))
        return _page(db, stmt, page)

    @router.patch("/admin/reviews/{review_id}", status_code=204)
    def moderate_review(review_id: Identifier, data: VisibilityDecision, user=admin, db=database):
        allowed = select(Activity.id).where(Activity.id == reviews.c.activity_id,
                                            Activity.visibility == "public").exists()
        changed = db.scalar(reviews.update().where(
            reviews.c.id == review_id, allowed,
            reviews.c.hidden_at.is_(None) if data.hidden else reviews.c.hidden_at.is_not(None),
        ).values(hidden_at=utc_now() if data.hidden else None).returning(reviews.c.id))
        if changed is None and db.scalar(select(reviews.c.id).where(reviews.c.id == review_id, allowed)) is None:
            raise not_found()
        if changed is not None:
            audit(db, user.id, "hide_review" if data.hidden else "restore_review", data.reason, review_id=review_id)
        db.commit()

    @router.patch("/admin/activities/{activity_id}/visibility", status_code=204)
    def moderate_activity(activity_id: Identifier, data: VisibilityDecision, user=admin, db=database):
        activity = lock_activity(db, activity_id)
        if activity.visibility != "public":
            raise not_found()
        if activity.moderation_hidden != data.hidden:
            activity.moderation_hidden = data.hidden
            audit(db, user.id, "hide_activity" if data.hidden else "restore_activity", data.reason,
                  activity_id=activity.id)
        db.commit()

    @router.get("/admin/moderation-decisions")
    def decisions(page: Page = Query(), _=admin, db=database):
        return _page(db, select(moderation_decisions).order_by(moderation_decisions.c.id.desc()), page)

    @router.get("/admin/statistics")
    def stats(_=admin, db=database):
        timestamp = User.created_at
        if db.get_bind().dialect.name == "postgresql":
            timestamp = func.timezone("UTC", timestamp)
        day = func.date(timestamp).label("day")
        registration = select(day, func.count().label("count")).group_by(day).order_by(day.desc()).limit(30)
        totals = db.execute(text("SELECT id, name, activities, completed FROM v_admin_category_totals "
                                 "ORDER BY activities DESC, id")).mappings()
        interests = select(Interest.id, Interest.name, func.count(user_interests.c.user_id).label("users")).join(
            user_interests, user_interests.c.interest_id == Interest.id,
        ).where(Interest.archived.is_(False)).group_by(Interest.id, Interest.name).order_by(
            func.count(user_interests.c.user_id).desc(), Interest.id,
        ).limit(20)
        queue = select(reports.c.status, func.count().label("count")).group_by(reports.c.status)
        return {"users": db.scalar(select(func.count(User.id))),
                "activities": db.scalar(select(func.count(Activity.id))),
                "completed_activities": db.scalar(select(func.count(Activity.id)).where(Activity.status == "completed")),
                "registrations": [dict(row) for row in db.execute(registration).mappings()],
                "categories": [dict(row) for row in totals],
                "interests": [dict(row) for row in db.execute(interests).mappings()],
                "reports": {row.status: row.count for row in db.execute(queue)}}

    return router
