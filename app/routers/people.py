"""Пошук людей і публічний профіль.

Публічно видно ім'я, вік, район, опис, інтереси й аватар.
Email, дату народження та службові поля не показуємо нікому, крім власника.
"""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from .. import config
from ..db import get_db
from ..models import Activity, User, user_interests, user_match
from ..schemas import age
from ..security import current_user, now
from .friends import friendship_status

router = APIRouter(prefix="/api/users", tags=["Люди"])


def years_ago(years: int) -> date:
    today = date.today()
    try:
        return today.replace(year=today.year - years)
    except ValueError:  # 29 лютого в невисокосному році
        return today.replace(year=today.year - years, day=28)


def interests_by_user(db: Session, user_ids: list[int]) -> dict[int, list[int]]:
    """Інтереси одразу для кількох людей одним запитом."""
    result = {user_id: [] for user_id in user_ids}
    rows = db.execute(select(user_interests).where(user_interests.c.user_id.in_(user_ids)))
    for user_id, interest_id in rows:
        result[user_id].append(interest_id)
    return result


def public_card(user: User, interest_ids: list[int], match_percent: int, shared_count: int) -> dict:
    return {
        "id": user.id,
        "name": user.name,
        "age": age(user.birth_date),
        "district_id": user.district_id,
        "bio": user.bio,
        "interest_ids": interest_ids,
        "has_avatar": user.avatar_file is not None,
        "match_percent": match_percent,
        "shared_count": shared_count,
    }


def with_match(viewer_id: int):
    """Запит «люди + мій збіг з ними» через представлення v_user_match.

    LEFT JOIN, бо людей без спільних інтересів у представленні немає: для них збіг 0 %.
    """
    return (
        select(User,
               func.coalesce(user_match.c.match_percent, 0).label("match_percent"),
               func.coalesce(user_match.c.shared_count, 0).label("shared_count"))
        .outerjoin(user_match, and_(user_match.c.viewer_id == viewer_id, user_match.c.other_id == User.id))
        .where(User.is_blocked.is_(False))
    )


@router.get("")
def search_people(
    min_age: int | None = Query(None, ge=16, le=100),
    max_age: int | None = Query(None, ge=16, le=100),
    district_id: int | None = None,
    interest_id: list[int] = Query([], max_length=20),
    offset: int = Query(0, ge=0),
    limit: int = Query(12, ge=1, le=50),
    viewer: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    query = with_match(viewer.id).where(User.id != viewer.id)
    if min_age is not None:
        query = query.where(User.birth_date <= years_ago(min_age))
    if max_age is not None:
        query = query.where(User.birth_date > years_ago(max_age + 1))
    if district_id is not None:
        query = query.where(User.district_id == district_id)
    if interest_id:
        # Людина має хоча б один з обраних інтересів.
        has_interest = select(user_interests.c.user_id).where(user_interests.c.interest_id.in_(interest_id))
        query = query.where(User.id.in_(has_interest))

    query = query.order_by(func.coalesce(user_match.c.match_percent, 0).desc(), User.name, User.id)
    rows = db.execute(query.offset(offset).limit(limit + 1)).all()
    has_more = len(rows) > limit
    rows = rows[:limit]

    interests = interests_by_user(db, [user.id for user, _, _ in rows])
    items = [public_card(user, interests[user.id], percent, shared) for user, percent, shared in rows]
    return {"items": items, "has_more": has_more}


@router.get("/{user_id}")
def read_person(user_id: int, viewer: User = Depends(current_user), db: Session = Depends(get_db)):
    row = db.execute(with_match(viewer.id).where(User.id == user_id)).first()
    if row is None:
        raise HTTPException(404, "Людину не знайдено")
    user, percent, shared = row
    card = public_card(user, interests_by_user(db, [user.id])[user.id], percent, shared)

    upcoming = db.scalars(
        select(Activity)
        .where(Activity.host_id == user.id, Activity.status == "open", Activity.starts_at > now())
        .order_by(Activity.starts_at)
        .limit(10)
    )
    card["activities"] = [
        {"id": a.id, "title": a.title, "starts_at": a.starts_at.isoformat()} for a in upcoming
    ]
    card["friendship"] = friendship_status(db, viewer.id, user.id)
    return card


@router.get("/{user_id}/avatar")
def read_avatar(user_id: int, viewer: User = Depends(current_user), db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if user is None or user.avatar_file is None or user.is_blocked:
        raise HTTPException(404, "Аватара немає")
    return FileResponse(config.MEDIA_DIR / user.avatar_file, media_type="image/webp",
                        headers={"Cache-Control": "private, no-cache"})
