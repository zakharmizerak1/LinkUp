from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from threading import Barrier

import pytest
from alembic import command
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import Base, create_database_engine, utc_now
from app.models import Activity, Category, Interest, JoinRequest, User, user_interests, user_profiles
from app.people_search import PeopleSearch, search_people, visible_profile
from app.social import (SocialError, block_user, change_friendship, set_activity_invitation,
                        set_favorite, unblock_user)
from app.social_schema import activity_invitations, blocked_users, favorites, friendships
from app.social_search import (Page, RadiusSearch, list_blocks, list_favorites, list_friendships,
                               radius_activities, recommend_people)
from app.social_visibility import direct_contact_allowed, visible_activity


@pytest.fixture(params=["sqlite", "postgresql"])
def social_engine(request, tmp_path):
    if request.param == "sqlite":
        engine = create_database_engine(f"sqlite:///{(tmp_path / 'social.db').as_posix()}")
        Base.metadata.create_all(engine)
        request.addfinalizer(engine.dispose)
    else:
        engine = request.getfixturevalue("postgres_engine")
        command.upgrade(request.getfixturevalue("alembic_config"), "head")
    return engine


@pytest.fixture
def setup_data(social_engine):
    with Session(social_engine) as db, db.begin():
        db.add_all([User(id=i, name=f"User {i}", email=f"u{i}@example.test", password_hash="test")
                    for i in range(1, 6)])
        db.add_all([Category(id=1, name="walk"), Interest(id=1, name="hiking"),
                    Interest(id=2, name="coffee"), Interest(id=3, name="archived", archived=True)])
        db.flush()
        db.execute(user_profiles.insert(), [
            dict(user_id=i, birth_date=date(2000, 1, 1), onboarding_completed=True, show_interests=i != 4)
            for i in range(1, 6)
        ])
        db.execute(user_interests.insert(), [
            dict(user_id=user_id, interest_id=interest_id)
            for user_id, interest_id in ((1, 1), (1, 3), (2, 1), (2, 2), (3, 1), (4, 1), (5, 1))
        ])
        start = utc_now() + timedelta(days=1)
        db.add_all([
            Activity(id=i, title=f"Activity {i}", city="Lviv", host_id=1, category_id=1,
                     starts_at=start, visibility=visibility, latitude=49.84 if coords else None,
                     longitude=24.03 if coords else None)
            for i, visibility, coords in ((1, "private", True), (2, "public", True), (3, "public", False))
        ])
        db.flush()
        db.add_all([JoinRequest(activity_id=1, user_id=3, status="accepted"),
                    JoinRequest(activity_id=2, user_id=2, status="pending")])


def test_friendship_directions_and_bilateral_block(social_engine, setup_data):
    with Session(social_engine) as db, db.begin():
        assert change_friendship(db, 2, 1, "request") == "pending"
        assert change_friendship(db, 2, 1, "request") == "pending"
        assert list_friendships(db, 1, Page())["items"][0]["outgoing"] is False
        with pytest.raises(SocialError, match="conflict"):
            change_friendship(db, 2, 1, "accept")
        assert change_friendship(db, 2, 1, "withdraw") == "withdrawn"
        change_friendship(db, 1, 2, "request")
        assert change_friendship(db, 2, 1, "reject") == "rejected"
        change_friendship(db, 1, 2, "request")
        change_friendship(db, 2, 1, "accept")
        assert db.scalar(select(direct_contact_allowed(1, 2)))
        assert change_friendship(db, 1, 2, "remove") == "removed"
        change_friendship(db, 1, 2, "request")
        change_friendship(db, 2, 1, "accept")
        block_user(db, 1, 2)
        block_user(db, 1, 2)
        block_user(db, 2, 1)
        assert list_blocks(db, 1, Page())["items"][0]["user_id"] == 2
        assert list_friendships(db, 1, Page())["items"] == []
        assert not db.scalar(select(direct_contact_allowed(1, 2)))
        for viewer, target in ((1, 2), (2, 1)):
            assert visible_profile(db, viewer, target) is None
            assert not search_people(db, viewer, PeopleSearch(q=f"User {target}"))["items"]
        unblock_user(db, 1, 2)
        with pytest.raises(SocialError, match="not_found"):
            change_friendship(db, 1, 2, "request")
        unblock_user(db, 2, 1)
        assert visible_profile(db, 1, 2)["id"] == 2
        assert not db.scalar(select(direct_contact_allowed(1, 2)))
        assert db.scalar(select(friendships.c.status)) == "blocked"


def test_radius_favorites_and_block_revoke_access(social_engine, setup_data):
    query = RadiusSearch(lat=49.84, lon=24.03, radius_km=0.01)
    with Session(social_engine) as db, db.begin():
        assert [r["id"] for r in radius_activities(db, 1, query)["items"]] == [1, 2]
        assert [r["id"] for r in radius_activities(db, 3, query)["items"]] == [1]
        assert not radius_activities(db, 2, query)["items"]
        with pytest.raises(SocialError, match="not_found"):
            set_favorite(db, 2, 1, True)
        set_activity_invitation(db, 1, 2, 1, True)
        assert db.scalar(select(Activity.id).where(Activity.id == 1, visible_activity(2))) == 1
        assert not radius_activities(db, 2, query)["items"]
        set_favorite(db, 2, 1, True)
        set_favorite(db, 2, 1, True)
        assert list_favorites(db, 2, Page())["items"][0]["id"] == 1
        assert db.scalar(select(func.count()).select_from(favorites)) == 1
        block_user(db, 2, 1)
        assert not list_favorites(db, 2, Page())["items"]
        assert db.scalar(select(activity_invitations.c.revoked_at)) is not None
        assert db.scalar(select(JoinRequest.end_reason).where(JoinRequest.user_id == 2)) == "closed"
        unblock_user(db, 2, 1)
        assert not list_favorites(db, 2, Page())["items"]
        set_favorite(db, 2, 1, False)
        block_user(db, 1, 3)
        assert db.scalar(select(JoinRequest.status).where(JoinRequest.user_id == 3)) == "accepted"
        assert not radius_activities(db, 3, query)["items"]
        unblock_user(db, 1, 3)
        member = db.scalar(select(JoinRequest).where(JoinRequest.user_id == 3))
        member.ended_at = utc_now()
        member.end_reason = "left"
        assert not radius_activities(db, 3, query)["items"]


def test_recommendation_visibility_and_sql_math(social_engine, setup_data):
    with Session(social_engine) as db, db.begin():
        first = recommend_people(db, 1, Page(limit=1))
        assert first["next_offset"] == 1
        assert first["items"][0]["id"] == 3
        rows = recommend_people(db, 1, Page(offset=1))["items"]
        assert [(r["id"], r["match_percent"], r["common_interests"]) for r in rows] == [(5, 100, 1), (2, 50, 1)]
        block_user(db, 3, 1)
        assert [r["id"] for r in recommend_people(db, 1, Page())["items"]] == [5, 2]
        assert recommend_people(db, 999, Page())["items"] == []
        assert db.scalar(select(func.jaccard_percent(0, 0))) == 0
        assert db.scalar(select(func.distance_km(0.0, 0.0, 0.0, 1.0))) == pytest.approx(111.194927)


def test_integrity_and_rollback(social_engine, setup_data):
    with Session(social_engine) as db:
        for statement in (
            blocked_users.insert().values(blocker_id=1, blocked_id=1, created_at=utc_now()),
            blocked_users.insert().values(blocker_id=1, blocked_id=999, created_at=utc_now()),
            friendships.insert().values(low_id=2, high_id=1, requested_by=1, status="pending", updated_at=utc_now()),
            friendships.insert().values(low_id=1, high_id=2, requested_by=3, status="pending", updated_at=utc_now()),
            Activity.__table__.update().where(Activity.id == 1).values(visibility="unknown"),
        ):
            with pytest.raises(IntegrityError), db.begin_nested():
                db.execute(statement)
        change_friendship(db, 1, 2, "request")
        set_activity_invitation(db, 1, 2, 1, True)
        db.commit()
        block_user(db, 1, 2)
        db.rollback()
        assert db.scalar(select(func.count()).select_from(blocked_users)) == 0
        assert db.scalar(select(friendships.c.status)) == "pending"
        assert db.scalar(select(activity_invitations.c.revoked_at)) is None
        assert db.scalar(select(JoinRequest.ended_at).where(JoinRequest.user_id == 2)) is None


def _race(engine, left, right):
    start = Barrier(2)

    def run(operation):
        with engine.connect() as connection, Session(connection) as db:
            start.wait(timeout=10)
            try:
                with db.begin():
                    return operation(db)
            except SocialError as exc:
                return str(exc)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = [pool.submit(run, operation) for operation in (left, right)]
        return [result.result(timeout=15) for result in results]


def test_concurrent_inverse_requests_and_accept_vs_block(social_engine, setup_data):
    a, b = _race(social_engine, lambda db: change_friendship(db, 1, 2, "request"),
                 lambda db: change_friendship(db, 2, 1, "request"))
    assert sorted((a, b)) == ["conflict", "pending"]
    with Session(social_engine) as db:
        assert db.scalar(select(func.count()).select_from(friendships)) == 1
    recipient, sender = (2, 1) if a == "pending" else (1, 2)
    outcome, _ = _race(social_engine, lambda db: change_friendship(db, recipient, sender, "accept"),
                       lambda db: block_user(db, sender, recipient))
    assert outcome in {"accepted", "not_found"}
    with Session(social_engine) as db:
        assert db.scalar(select(friendships.c.status)) == "blocked"
        assert not db.scalar(select(direct_contact_allowed(sender, recipient)))


def test_postgresql_social_upgrade_preserves_existing_activity(alembic_config):
    config = alembic_config
    connection = config.attributes["connection"]
    command.upgrade(config, "0005_profiles_onboarding")
    connection.exec_driver_sql(
        "INSERT INTO users (id, name, email, password_hash, city, bio, created_at) "
        "VALUES (1, 'Host', 'host@example.test', 'test', 'Lviv', '', CURRENT_TIMESTAMP)"
    )
    connection.exec_driver_sql("INSERT INTO categories (id, name) VALUES (1, 'walk')")
    connection.exec_driver_sql(
        "INSERT INTO activities (id, host_id, category_id, title, description, city, location, "
        "starts_at, max_participants, created_at) VALUES "
        "(1, 1, 1, 'Old activity', '', 'Lviv', '', CURRENT_TIMESTAMP, 4, CURRENT_TIMESTAMP)"
    )
    connection.commit()
    command.upgrade(config, "head")
    assert connection.execute(select(Activity.title, Activity.visibility)).one() == ("Old activity", "public")
    connection.rollback()
    command.downgrade(config, "0005_profiles_onboarding")
    assert connection.scalar(select(Activity.title)) == "Old activity"
    connection.rollback()


def test_concurrent_direct_send_vs_block(social_engine, setup_data):
    from app.social_api import _find_pair, _open_chat, _send_direct
    from app.social_schema import direct_messages

    with Session(social_engine) as db, db.begin():
        change_friendship(db, 1, 2, "request")
        change_friendship(db, 2, 1, "accept")
        chat = _open_chat(db, 1, 2)["conversation_id"]

    outcome, _ = _race(social_engine, lambda db: _send_direct(db, 1, chat, "Atomic message"),
                       lambda db: block_user(db, 2, 1))
    with Session(social_engine) as db:
        with pytest.raises(SocialError, match="not_found"):
            _find_pair(db, 1, chat)
        assert db.scalar(select(func.count()).select_from(direct_messages)) == (
            0 if outcome == "not_found" else 1
        )


def test_geographic_coordinates_are_removed_from_uvicorn_log():
    from logging import LogRecord

    from app.privacy_logging import GeographicQueryFilter

    args = ("test", "GET", "/api/activities?l%61t=49.84&lon=24.03&radius_km=1", "1.1", 200)
    record = LogRecord("uvicorn.access", 20, "", 0, "%s %s %s %s %s", args, None)
    assert GeographicQueryFilter().filter(record)
    assert "49.84" not in record.getMessage()
    assert record.args[2] == "/api/activities"


def test_competing_reviews_and_rollback(social_engine, setup_data):
    from sqlalchemy import update
    from app.api_errors import ApiError
    from app.engagement_api import ReviewInput, create_review
    from app.engagement_schema import notification_events, reviews

    with Session(social_engine) as db, db.begin():
        db.execute(update(Activity).where(Activity.id == 1).values(
            status="completed", closed_at=utc_now(),
        ))
    review = ReviewInput(subject_id=3, rating=4)
    with Session(social_engine) as db:
        create_review(db, 1, 1, review)
        db.rollback()
        assert db.scalar(select(func.count()).select_from(reviews)) == 0
        assert db.scalar(select(func.count()).select_from(notification_events)) == 0

    def attempt(db):
        try:
            create_review(db, 1, 1, review)
        except ApiError as exc:
            raise SocialError(exc.code) from exc
        return "created"

    assert sorted(_race(social_engine, attempt, attempt)) == ["created", "duplicate_review"]
    with Session(social_engine) as db:
        assert db.scalar(select(func.count()).select_from(reviews)) == 1
        assert db.scalar(select(func.count()).select_from(notification_events)) == 1
