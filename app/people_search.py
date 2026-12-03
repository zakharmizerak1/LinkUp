"""Internal people-search query. Applies the shared visibility policy before any filters."""

from calendar import monthrange
from datetime import date, time

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import Select, and_, case, func, or_, select, true
from sqlalchemy.orm import Session

from .models import (profile_photos, 
    Category, Interest, User, user_goals, user_interests, user_preferences,
    user_preferred_categories, user_profiles,
)
from .profiles import Budget, Code, IdList, PositiveId, lviv_today
from .social_visibility import visible_profile_ids


class PeopleSearch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    q: str | None = Field(default=None, max_length=100)
    age_min: int | None = Field(default=None, ge=0, le=150)
    age_max: int | None = Field(default=None, ge=0, le=150)
    district_id: PositiveId | None = None
    interest_ids: IdList = Field(default_factory=list)
    goal_ids: IdList = Field(default_factory=list)
    category_ids: IdList = Field(default_factory=list)
    group_size: int | None = Field(default=None, ge=2, le=100)
    at_time: time | None = None
    budget: Budget | None = None
    activity_format: Code | None = None
    limit: int = Field(default=20, ge=1, le=50)
    offset: int = Field(default=0, ge=0, le=2147483647)

    @model_validator(mode="after")
    def check_filters(self):
        if self.age_min is not None and self.age_max is not None and self.age_min > self.age_max:
            raise ValueError("Нижня межа віку перевищує верхню")
        if self.at_time is not None and self.at_time.tzinfo is not None:
            raise ValueError("Потрібен місцевий час Львова без зміщення")
        return self


def _years_before(today: date, years: int) -> date:
    year = today.year - years
    return today.replace(year=year, day=min(today.day, monthrange(year, today.month)[1]))


def _age_on(birthday: date, today: date) -> int:
    return today.year - birthday.year - ((today.month, today.day) < (birthday.month, birthday.day))


def _matching_choice(table, column, ids, *, lookup=None):
    statement = select(1).select_from(table).where(table.c.user_id == User.id, column.in_(ids))
    if lookup is not None:
        statement = statement.join(lookup, lookup.c.id == column).where(lookup.c.archived.is_(False))
    return statement.exists()


def search_people(db: Session, viewer_id: int, criteria: PeopleSearch, *,
                  allowed_user_ids: Select | None = None, today: date | None = None,
                  include_viewer: bool = False) -> dict:
    """Return a page limited by the shared visibility policy and any caller restriction."""
    today = today or lviv_today()
    profile = user_profiles.c
    preferences = user_preferences.c
    sqlite = db.get_bind().dialect.name == "sqlite"
    normalized_name = func.linkup_casefold(User.name) if sqlite else func.lower(User.name)
    stmt = select(
        User.id, User.name, User.bio,
        case((profile.show_age.is_(True), profile.birth_date), else_=None).label("visible_birth_date"),
        case((profile.show_district.is_(True), preferences.district_id), else_=None).label("district_id"),
        # FR-014: аватар — частина картки, видимої тим самим правилам; галерея — окремо й лише з show_photos.
        select(profile_photos.c.id).where(profile_photos.c.user_id == User.id, profile_photos.c.kind == "avatar")
        .correlate(User).scalar_subquery().label("avatar_id"),
    ).join(user_profiles, profile.user_id == User.id).outerjoin(
        user_preferences, preferences.user_id == User.id
    ).where(true() if include_viewer else User.id != viewer_id, User.id.in_(visible_profile_ids(viewer_id)))
    if allowed_user_ids is not None:
        stmt = stmt.where(User.id.in_(allowed_user_ids))

    if criteria.q and criteria.q.strip():
        term = criteria.q.strip()
        stmt = stmt.where(normalized_name.contains(term.casefold(), autoescape=True) if sqlite
                          else User.name.icontains(term, autoescape=True))
    if criteria.age_min is not None or criteria.age_max is not None:
        stmt = stmt.where(profile.show_age.is_(True), profile.birth_date <= today)
        if criteria.age_min is not None:
            stmt = stmt.where(profile.birth_date <= _years_before(today, criteria.age_min))
        if criteria.age_max is not None:
            stmt = stmt.where(profile.birth_date > _years_before(today, criteria.age_max + 1))
    if criteria.district_id is not None:
        stmt = stmt.where(profile.show_district.is_(True), preferences.district_id == criteria.district_id)
    if criteria.interest_ids:
        stmt = stmt.where(profile.show_interests.is_(True), _matching_choice(
            user_interests, user_interests.c.interest_id, criteria.interest_ids, lookup=Interest.__table__
        ))
    if criteria.goal_ids:
        stmt = stmt.where(profile.show_goals.is_(True),
                          _matching_choice(user_goals, user_goals.c.goal_id, criteria.goal_ids))
    if criteria.category_ids:
        stmt = stmt.where(profile.show_preferences.is_(True), _matching_choice(
            user_preferred_categories, user_preferred_categories.c.category_id,
            criteria.category_ids, lookup=Category.__table__,
        ))
    if criteria.group_size is not None:
        stmt = stmt.where(
            profile.show_preferences.is_(True),
            or_(preferences.group_min.is_not(None), preferences.group_max.is_not(None)),
            or_(preferences.group_min.is_(None), preferences.group_min <= criteria.group_size),
            or_(preferences.group_max.is_(None), preferences.group_max >= criteria.group_size),
        )
    if criteria.at_time is not None:
        start, end = preferences.time_from, preferences.time_to
        stmt = stmt.where(profile.show_preferences.is_(True), or_(
            and_(start <= end, start <= criteria.at_time, end >= criteria.at_time),
            and_(start > end, or_(start <= criteria.at_time, end >= criteria.at_time)),
        ))
    if criteria.budget is not None:
        stmt = stmt.where(profile.show_preferences.is_(True), preferences.budget_max >= criteria.budget)
    if criteria.activity_format is not None:
        stmt = stmt.where(profile.show_preferences.is_(True), preferences.activity_format == criteria.activity_format)

    rows = db.execute(stmt.order_by(normalized_name, User.id)
                      .offset(criteria.offset).limit(criteria.limit + 1)).mappings().all()
    items = []
    for row in rows[:criteria.limit]:
        birthday = row["visible_birth_date"]
        items.append({"id": row["id"], "name": row["name"], "bio": row["bio"], "district_id": row["district_id"],
                      "avatar_url": f"/api/photos/{row['avatar_id']}?size=thumb" if row["avatar_id"] else None,
                      "age": _age_on(birthday, today) if birthday is not None and birthday <= today else None})
    return {"items": items, "next_offset": criteria.offset + criteria.limit if len(rows) > criteria.limit else None}


def visible_profile(db: Session, viewer_id: int, user_id: int) -> dict | None:
    # Власник бачить свою картку в тій самій публічній проєкції, що й інші («Як мене бачать інші»).
    items = search_people(db, viewer_id, PeopleSearch(limit=1),
                          allowed_user_ids=select(User.id).where(User.id == user_id),
                          include_viewer=viewer_id == user_id)["items"]
    return items[0] if items else None
