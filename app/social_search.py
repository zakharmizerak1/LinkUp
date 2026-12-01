"""Internal search projections with privacy enforced in SQL."""
from typing import Annotated

from pydantic import BaseModel, Field
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from .models import Activity, Interest, User, user_interests, user_profiles
from .social_schema import blocked_users, favorites, friendships
from .social_visibility import exact_location_allowed, group_chat_allowed, visible_activity, visible_profile_ids, without_block


class Page(BaseModel):
    offset: Annotated[int, Field(ge=0, le=2147483647)] = 0
    limit: Annotated[int, Field(ge=1, le=50)] = 20


class RadiusSearch(Page):
    lat: Annotated[float, Field(ge=-90, le=90, allow_inf_nan=False)]
    lon: Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)]
    radius_km: Annotated[float, Field(gt=0, allow_inf_nan=False)]
    category_id: Annotated[int, Field(gt=0)] | None = None


def _page(db, stmt, page):
    rows = db.execute(stmt.offset(page.offset).limit(page.limit + 1)).mappings().all()
    return {"items": [dict(row) for row in rows[:page.limit]],
            "next_offset": page.offset + page.limit if len(rows) > page.limit else None}


def recommend_people(db: Session, viewer_id: int, page: Page) -> dict:
    interests = user_interests.c
    active = select(interests.user_id, interests.interest_id).join(
        Interest, Interest.id == interests.interest_id,
    ).where(Interest.archived.is_(False)).cte("active_interests")
    mine = select(active.c.interest_id).where(active.c.user_id == viewer_id).cte("my_interests")
    counts = select(
        active.c.user_id,
        func.count().label("total"),
        func.count(mine.c.interest_id).label("shared"),
    ).select_from(active.outerjoin(mine, mine.c.interest_id == active.c.interest_id)).where(
        active.c.user_id.in_(visible_profile_ids(viewer_id)), active.c.user_id != viewer_id,
        active.c.user_id.in_(select(user_profiles.c.user_id).where(user_profiles.c.show_interests.is_(True))),
    ).group_by(active.c.user_id).subquery()
    mine_count = select(func.count()).select_from(mine).scalar_subquery()
    score = func.jaccard_percent(counts.c.shared, counts.c.total + mine_count - counts.c.shared)
    stmt = select(User.id, User.name, counts.c.shared.label("common_interests"),
                  score.label("match_percent")).join(counts, counts.c.user_id == User.id).where(
        counts.c.shared > 0,
    ).order_by(score.desc(), counts.c.shared.desc(), User.id)
    return _page(db, stmt, page)


def radius_activities(db: Session, viewer_id: int, criteria: RadiusSearch) -> dict:
    location_allowed = exact_location_allowed(viewer_id)
    distance = case((location_allowed, func.distance_km(
        criteria.lat, criteria.lon, Activity.latitude, Activity.longitude,
    )), else_=None).label("distance_km")
    candidates = select(Activity.id, Activity.title, Activity.starts_at, distance).where(
        Activity.status == "open", visible_activity(viewer_id), location_allowed,
        Activity.latitude.is_not(None), Activity.longitude.is_not(None),
    )
    if criteria.category_id is not None:
        candidates = candidates.where(Activity.category_id == criteria.category_id)
    rows = candidates.subquery()
    stmt = select(rows).where(rows.c.distance_km <= criteria.radius_km).order_by(
        rows.c.distance_km, rows.c.starts_at, rows.c.id,
    )
    return _page(db, stmt, criteria)


def list_favorites(db: Session, viewer_id: int, page: Page) -> dict:
    stmt = select(Activity.id, Activity.title, Activity.starts_at).join(
        favorites, favorites.c.activity_id == Activity.id,
    ).where(favorites.c.user_id == viewer_id, visible_activity(viewer_id),
            or_(Activity.status != "cancelled", group_chat_allowed(viewer_id))).order_by(
        favorites.c.created_at.desc(), Activity.id,
    )
    return _page(db, stmt, page)


def list_blocks(db: Session, viewer_id: int, page: Page) -> dict:
    blocks = blocked_users.c
    stmt = select(blocks.blocked_id.label("user_id"), blocks.created_at).where(
        blocks.blocker_id == viewer_id,
    ).order_by(blocks.blocked_id)
    return _page(db, stmt, page)


def list_friendships(db: Session, viewer_id: int, page: Page) -> dict:
    friend = friendships.c
    other = case((friend.low_id == viewer_id, friend.high_id), else_=friend.low_id)
    stmt = select(other.label("user_id"), friend.status,
                  (friend.requested_by == viewer_id).label("outgoing")).where(
        or_(friend.low_id == viewer_id, friend.high_id == viewer_id), friend.status.in_(("pending", "accepted")),
        without_block(viewer_id, other),
    ).order_by(friend.updated_at.desc(), other)
    return _page(db, stmt, page)
