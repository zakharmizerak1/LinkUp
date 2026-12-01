"""Private profile persistence. The caller authenticates the owner and owns the commit."""

from datetime import date, datetime, time
from decimal import Decimal
from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from pydantic_core import PydanticCustomError
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .models import (
    Category, Interest, User, districts, goals, user_goals, user_interests,
    user_preferences, user_preferred_categories, user_profiles,
)

PositiveId = Annotated[int, Field(gt=0, le=2147483647)]
IdList = Annotated[list[PositiveId], Field(max_length=100)]
Code = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)]
Budget = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]


def lviv_today() -> date:
    return datetime.now(ZoneInfo("Europe/Kyiv")).date()


class ProfilePreferences(BaseModel):
    model_config = ConfigDict(extra="forbid")

    district_id: PositiveId | None = None
    age_min: int | None = Field(None, ge=0, le=150)
    age_max: int | None = Field(None, ge=0, le=150)
    group_min: int | None = Field(None, ge=2, le=100)
    group_max: int | None = Field(None, ge=2, le=100)
    time_from: time | None = None
    time_to: time | None = None
    budget_max: Budget | None = None
    activity_format: Code | None = None

    @model_validator(mode="after")
    def check_ranges(self):
        for field, lower, upper in (("age_max", self.age_min, self.age_max),
                                    ("group_max", self.group_min, self.group_max)):
            if lower is not None and upper is not None and lower > upper:
                raise PydanticCustomError("profile_field", "Нижня межа перевищує верхню", {"field": field})
        if (self.time_from is None) != (self.time_to is None):
            field = "time_from" if self.time_from is None else "time_to"
            raise PydanticCustomError("profile_field", "Обидві межі часу задаються разом", {"field": field})
        for field, value in (("time_from", self.time_from), ("time_to", self.time_to)):
            if value is not None and value.tzinfo is not None:
                raise PydanticCustomError("profile_field", "Потрібен місцевий час Львова без зміщення", {"field": field})
        return self


class ProfileVisibility(BaseModel):
    model_config = ConfigDict(extra="forbid")

    show_age: bool = False
    show_gender: bool = False
    show_district: bool = False
    show_interests: bool = True
    show_goals: bool = False
    show_preferences: bool = False
    show_history: bool = False
    show_photos: bool = False


class ProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)]
    bio: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] = ""
    birth_date: date | None = None
    gender: Code | None = None
    photo_key: Annotated[str, StringConstraints(
        min_length=1, max_length=255, pattern=r"^[A-Za-z0-9][A-Za-z0-9_/-]*(\.[A-Za-z0-9]+)?$",
    )] | None = None
    interest_ids: IdList = Field(default_factory=list)
    goal_ids: IdList = Field(default_factory=list)
    preferred_category_ids: IdList = Field(default_factory=list)
    preferences: ProfilePreferences = Field(default_factory=ProfilePreferences)
    visibility: ProfileVisibility = Field(default_factory=ProfileVisibility)

    @model_validator(mode="after")
    def check_unique_choices(self):
        for field in ("interest_ids", "goal_ids", "preferred_category_ids"):
            ids = getattr(self, field)
            if len(set(ids)) != len(ids):
                raise PydanticCustomError("profile_field", "Значення довідника повторюються", {"field": field})
        return self


class ProfileNotFound(LookupError):
    pass


class ProfileValidationError(ValueError):
    def __init__(self, message: str, field: str):
        super().__init__(message)
        self.field = field


def _replace_choices(db, user_id, link, column, lookup, ids, *, archived=None):
    old = set(db.scalars(select(column).where(link.c.user_id == user_id)))
    new = set(ids)
    added, removed = new - old, old - new
    if added:
        valid = select(lookup.c.id).where(lookup.c.id.in_(added)).order_by(lookup.c.id)
        if archived is not None:
            valid = valid.where(archived.is_(False))
        if set(db.scalars(valid.with_for_update(read=True))) != added:
            raise ProfileValidationError(f"Недоступне значення довідника {lookup.name}",
                                         "preferred_category_ids" if link is user_preferred_categories else column.name + "s")
        db.execute(link.insert(), [{"user_id": user_id, column.name: value} for value in sorted(added)])
    if removed:
        db.execute(link.delete().where(link.c.user_id == user_id, column.in_(removed)))


def _save_row(db, table, user_id, values):
    exists = db.scalar(select(table.c.user_id).where(table.c.user_id == user_id))
    if exists is None:
        db.execute(table.insert().values(user_id=user_id, **values))
    else:
        db.execute(table.update().where(table.c.user_id == user_id).values(**values))


def save_profile(db: Session, user_id: int, data: ProfileUpdate, *, complete: bool = False) -> None:
    """Replace the profile in the caller's transaction, with a savepoint for validation failures."""
    if data.birth_date is not None and data.birth_date > lviv_today():
        raise ProfileValidationError("Дата народження не може бути в майбутньому", "birth_date")
    user = User.__table__
    # The SQLite write also starts a real transaction before SAVEPOINT in sqlite3 legacy mode.
    if db.get_bind().dialect.name == "sqlite":
        db.execute(update(user).where(user.c.id == user_id).values(name=user.c.name))
    if db.scalar(select(user.c.id).where(user.c.id == user_id).with_for_update()) is None:
        raise ProfileNotFound(user_id)

    with db.begin_nested():
        completed = db.scalar(select(user_profiles.c.onboarding_completed).where(
            user_profiles.c.user_id == user_id
        ))
        completed = bool(completed or complete)
        if completed and data.birth_date is None:
            raise ProfileValidationError("Для завершеної анкети потрібна дата народження", "birth_date")
        district_id = data.preferences.district_id
        if district_id is not None and db.scalar(select(districts.c.id).where(districts.c.id == district_id)) is None:
            raise ProfileValidationError("Район не знайдено", "preferences.district_id")
        db.execute(update(user).where(user.c.id == user_id).values(name=data.name, bio=data.bio))
        _save_row(db, user_profiles, user_id, dict(
            birth_date=data.birth_date, gender=data.gender, photo_key=data.photo_key,
            onboarding_completed=completed, **data.visibility.model_dump(),
        ))
        _save_row(db, user_preferences, user_id, data.preferences.model_dump())
        interests = Interest.__table__
        categories = Category.__table__
        _replace_choices(db, user_id, user_interests, user_interests.c.interest_id, interests,
                         data.interest_ids, archived=interests.c.archived)
        _replace_choices(db, user_id, user_goals, user_goals.c.goal_id, goals, data.goal_ids)
        _replace_choices(db, user_id, user_preferred_categories, user_preferred_categories.c.category_id,
                         categories, data.preferred_category_ids, archived=categories.c.archived)


def read_profile(db: Session, user_id: int) -> dict:
    """Return owner-only data, including defaults for an existing legacy account."""
    user = db.execute(select(User.name, User.bio).where(User.id == user_id)).mappings().one_or_none()
    if user is None:
        raise ProfileNotFound(user_id)
    profile = db.execute(select(user_profiles).where(
        user_profiles.c.user_id == user_id
    )).mappings().one_or_none()
    preferences = db.execute(select(user_preferences).where(
        user_preferences.c.user_id == user_id
    )).mappings().one_or_none()

    def choices(table, column):
        return list(db.scalars(select(column).where(table.c.user_id == user_id).order_by(column)))

    details = dict(profile) if profile is not None else {}
    raw_preferences = dict(preferences) if preferences is not None else {}
    visibility = ProfileVisibility.model_validate(details, extra="ignore")
    return {
        "name": user["name"],
        "bio": user["bio"],
        "birth_date": details.get("birth_date"),
        "gender": details.get("gender"),
        "photo_key": details.get("photo_key"),
        "onboarding_completed": details.get("onboarding_completed", False),
        "visibility": visibility.model_dump(),
        "preferences": ProfilePreferences.model_validate(raw_preferences, extra="ignore").model_dump(),
        "interest_ids": choices(user_interests, user_interests.c.interest_id),
        "goal_ids": choices(user_goals, user_goals.c.goal_id),
        "preferred_category_ids": choices(user_preferred_categories, user_preferred_categories.c.category_id),
    }
