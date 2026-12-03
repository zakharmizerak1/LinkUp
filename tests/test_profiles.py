from datetime import date, time
from decimal import Decimal

import pytest
from alembic import command
from pydantic import ValidationError
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import Base, create_database_engine, prepare_sqlite
from app.models import Category, Interest, User, districts, goals, user_goals, user_interests, user_profiles
from app.people_search import PeopleSearch, search_people
from app.profiles import ProfileUpdate, ProfileValidationError, read_profile, save_profile


@pytest.fixture(params=["sqlite", "postgresql"])
def db(request, tmp_path):
    if request.param == "sqlite":
        engine = create_database_engine(f"sqlite:///{(tmp_path / 'profiles.db').as_posix()}")
        Base.metadata.create_all(engine)
        request.addfinalizer(engine.dispose)
    else:
        engine = request.getfixturevalue("postgres_engine")
        command.upgrade(request.getfixturevalue("alembic_config"), "head")
    with Session(engine) as session:
        yield session


@pytest.fixture
def people(db):
    with db.begin():
        users = [User(name=f"User {i}", email=f"profile{i}@example.test", password_hash="test")
                 for i in range(5)]
        db.add_all([*users, Category(name="Прогулянки"), Interest(name="Фотографія"),
                    Interest(name="Подорожі", archived=True)])
        db.execute(goals.insert().values(id=1, name="Знайти компанію"))
        db.execute(districts.insert().values(id=1, name="Галицький"))
        db.flush()
        return [user.id for user in users]


def profile(**overrides):
    fields = dict(
        name="  Олена _фото%  ", bio=" Прогулянки ", birth_date=date(2000, 2, 29),
        gender="unspecified", photo_key="avatars/picture.webp",
        interest_ids=[1], goal_ids=[1], preferred_category_ids=[1],
        preferences={
            "district_id": 1, "age_min": 20, "age_max": 40, "group_min": 2,
            "group_max": 5, "time_from": "20:00", "time_to": "02:00",
            "budget_max": "125.50", "activity_format": "outdoors",
        },
        visibility={"show_age": True, "show_district": True, "show_goals": True,
                    "show_preferences": True},
    )
    return ProfileUpdate(**(fields | overrides))


def test_profile_replaces_values_and_preserves_legacy_defaults(db, people):
    owner = people[0]
    with db.begin():
        legacy = read_profile(db, owner)
        assert legacy["birth_date"] is None and legacy["interest_ids"] == []
        assert not legacy["onboarding_completed"]
        save_profile(db, owner, profile(), complete=True)
        save_profile(db, owner, profile(), complete=True)
        stored = read_profile(db, owner)
        assert stored["name"] == "Олена _фото%" and stored["bio"] == "Прогулянки"
        assert stored["photo_key"] == "avatars/picture.webp" and stored["gender"] == "unspecified"
        assert stored["onboarding_completed"] and stored["visibility"]["show_goals"]
        assert stored["preferences"]["budget_max"] == Decimal("125.50")
        assert stored["preferences"]["time_to"] == time(2)
        assert stored["interest_ids"] == stored["goal_ids"] == stored["preferred_category_ids"] == [1]
        save_profile(db, owner, profile(interest_ids=[], goal_ids=[], preferred_category_ids=[]))
        updated = read_profile(db, owner)
        assert updated["onboarding_completed"]
        assert not any(updated[key] for key in ("interest_ids", "goal_ids", "preferred_category_ids"))


def test_invalid_ids_and_archived_choices_rollback_profile(db, people):
    owner = people[0]
    with db.begin():
        save_profile(db, owner, profile())
        expected = read_profile(db, owner)
        with pytest.raises(ProfileValidationError):
            save_profile(db, owner, profile(name="Changed", interest_ids=[], goal_ids=[999]))
        assert read_profile(db, owner) == expected
        with pytest.raises(ProfileValidationError):
            save_profile(db, owner, profile(interest_ids=[2]))
        db.execute(Interest.__table__.update().where(Interest.id == 1).values(archived=True))
        save_profile(db, owner, profile())
        assert read_profile(db, owner)["interest_ids"] == [1]

    with db.begin():
        save_profile(db, owner, profile(name="Rolled back"))
        db.rollback()
    assert read_profile(db, owner)["name"] == expected["name"]


def test_profile_schema_invariants(db, people):
    with db.begin():
        owner = people[0]
        save_profile(db, owner, profile(), complete=True)
        for statement in (
            user_goals.insert().values(user_id=owner, goal_id=999),
            user_interests.insert().values(user_id=owner, interest_id=1),
            user_profiles.update().where(user_profiles.c.user_id == owner).values(birth_date=None),
        ):
            with pytest.raises(IntegrityError), db.begin_nested():
                db.execute(statement)
        with pytest.raises(ProfileValidationError):
            save_profile(db, owner, profile(birth_date=None))
        with pytest.raises(ProfileValidationError):
            save_profile(db, owner, profile(birth_date=date(9999, 12, 31)))


def test_search_is_internal_and_respects_filter_visibility(db, people):
    viewer, visible, hidden, disallowed, incomplete = people
    with db.begin():
        for user_id in (viewer, visible, hidden, disallowed):
            visibility = {} if user_id == hidden else profile().visibility.model_dump()
            save_profile(db, user_id, profile(visibility=visibility), complete=True)
        save_profile(db, incomplete, profile())
        allowed = select(User.id).where(User.id != disallowed)
        today = date(2026, 3, 1)
        criteria = PeopleSearch(q="ФОТО%", age_min=26, age_max=26, district_id=1,
                                interest_ids=[1], goal_ids=[1], category_ids=[1],
                                group_size=4, at_time="00:30", budget="120.00", activity_format="outdoors")
        result = search_people(db, viewer, criteria, allowed_user_ids=allowed, today=today)
        assert result == {"items": [{"id": visible, "name": "Олена _фото%", "bio": "Прогулянки",
                                     "district_id": 1, "age": 26, "avatar_url": None}], "next_offset": None}
        assert not search_people(
            db, viewer, PeopleSearch(age_min=26), allowed_user_ids=allowed, today=date(2026, 2, 28)
        )["items"]
        first = search_people(db, viewer, PeopleSearch(limit=1), allowed_user_ids=allowed, today=today)
        second = search_people(db, viewer, PeopleSearch(limit=1, offset=first["next_offset"]),
                               allowed_user_ids=allowed, today=today)
        assert first["items"][0]["id"] == visible and first["next_offset"] == 1
        assert second["items"][0]["id"] == hidden and second["next_offset"] is None
        assert second["items"][0]["age"] is None and second["items"][0]["district_id"] is None
        for filter_ in ({"goal_ids": [1]}, {"group_size": 4}, {"at_time": "21:00"}, {"budget": "100"},
                        {"activity_format": "outdoors"}, {"category_ids": [1]}, {"district_id": 1}):
            page = search_people(db, viewer, PeopleSearch(**filter_), allowed_user_ids=allowed, today=today)
            assert [row["id"] for row in page["items"]] == [visible]
        assert not search_people(db, viewer, PeopleSearch(), allowed_user_ids=select(User.id).where(False))["items"]


def test_validate_profile_payload():
    for values in ({"interest_ids": [1, 1]}, {"name": "   "}, {"photo_key": "https://example.test/a"},
                   {"preferences": {"group_min": 7, "group_max": 4}},
                   {"preferences": {"time_from": "20:00"}},
                   {"preferences": {"budget_max": "-1"}}):
        with pytest.raises(ValidationError):
            profile(**values)


def test_sqlite_legacy_additive_compatibility(tmp_path):
    engine = create_database_engine(f"sqlite:///{(tmp_path / 'legacy-profiles.db').as_posix()}")
    try:
        with engine.begin() as conn:
            conn.execute(text("CREATE TABLE user_profiles (user_id INTEGER PRIMARY KEY, birth_date DATE)"))
        prepare_sqlite(engine)
        prepare_sqlite(engine)
        with engine.connect() as conn:
            assert "onboarding_completed" in {col["name"] for col in inspect(conn).get_columns("user_profiles")}
            with pytest.raises(IntegrityError):
                conn.execute(text("INSERT INTO user_profiles(user_id,onboarding_completed) VALUES (1,1)"))
    finally:
        engine.dispose()


def test_people_search_route_is_registered():
    from app.main import app

    assert "get" in app.openapi()["paths"]["/api/users"]
