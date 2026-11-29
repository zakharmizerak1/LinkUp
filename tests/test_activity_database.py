from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pytest
from alembic import command
from fastapi import HTTPException
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import utc_now
from app.models import Activity, Category, JoinRequest, User
from app.participation import participant_count, resolve_request


@pytest.fixture
def populated(postgres_engine, alembic_config):
    command.upgrade(alembic_config, "head")
    with Session(postgres_engine) as db, db.begin():
        category = Category(name="Тест")
        users = [
            User(name=f"Tester {index}", email=f"p{index}@example.test", password_hash="test")
            for index in range(3)
        ]
        db.add_all([category, *users])
        db.flush()
        activity = Activity(host_id=users[0].id, category_id=category.id, title="Meet",
                            city="Lviv", starts_at=utc_now() + timedelta(days=1), max_participants=2)
        db.add(activity)
        db.flush()
        requests = [JoinRequest(activity_id=activity.id, user_id=user.id) for user in users[1:]]
        db.add_all(requests)
        db.flush()
        return activity.id, users[0].id, [request.id for request in requests]


def test_competing_requests_cannot_exceed_capacity(postgres_engine, populated):
    activity_id, host_id, requests = populated
    simultaneous = Barrier(2, timeout=10)

    def accept(request_id):
        with Session(postgres_engine) as db:
            pid = db.scalar(select(func.pg_backend_pid()))
            simultaneous.wait()
            try:
                resolve_request(db, request_id, host_id, "accepted")
                db.commit()
                return pid, "accepted"
            except HTTPException as error:
                db.rollback()
                assert error.status_code == 409
                return pid, "pending"

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(accept, requests))
    assert len({pid for pid, _ in results}) == 2
    assert sorted(status for _, status in results) == ["accepted", "pending"]
    with Session(postgres_engine) as db:
        assert participant_count(db, activity_id) == 2
        rows = {row.status: row for row in db.scalars(select(JoinRequest))}
        assert set(rows) == {"accepted", "pending"}
        assert rows["accepted"].resolved_at is not None
        assert rows["pending"].resolved_at is None and rows["pending"].ended_at is None


def test_failed_write_rolls_back_acceptance(postgres_engine, populated):
    activity_id, host_id, requests = populated
    with Session(postgres_engine) as db:
        resolve_request(db, requests[0], host_id, "accepted")
        db.flush()
        with pytest.raises(IntegrityError):
            db.execute(text("UPDATE activities SET budget = -1 WHERE id = :id"), {"id": activity_id})
        db.rollback()
    with Session(postgres_engine) as db:
        assert participant_count(db, activity_id) == 1
        request = db.get(JoinRequest, requests[0])
        assert request.status == "pending" and request.resolved_at is None
        resolve_request(db, requests[1], host_id, "accepted")
        db.commit()


def test_sql_functions(postgres_engine, populated):
    with postgres_engine.connect() as db:
        assert db.scalar(text("SELECT jaccard_percent(0,0)")) == 0
        assert db.scalar(text("SELECT jaccard_percent(0,9)")) == 0
        assert db.scalar(text("SELECT jaccard_percent(1,4)")) == 25
        assert db.scalar(text("SELECT jaccard_percent(3,2)")) is None
        assert db.scalar(text("SELECT distance_km(49.84, 24.03, 49.84, 24.03)")) == 0
        assert db.scalar(text("SELECT distance_km(0, 0, 0, 1)")) == pytest.approx(111.195, abs=.001)
        assert db.scalar(text("SELECT distance_km(0, 1, 0, 0)")) == pytest.approx(111.195, abs=.001)
        assert db.scalar(text("SELECT distance_km(91, 0, 0, 0)")) is None


def test_sql_views(postgres_engine, populated):
    activity_id, host_id, requests = populated
    with Session(postgres_engine) as db:
        capacity = text("SELECT participant_count, spots_left FROM v_activity_capacity WHERE activity_id = :id")
        assert db.execute(capacity, {"id": activity_id}).one() == (1, 1)
        resolve_request(db, requests[0], host_id, "accepted")
        db.flush()
        assert db.execute(capacity, {"id": activity_id}).one() == (2, 0)
        db.execute(text("UPDATE activities SET status = 'completed', closed_at = now(), "
                        "created_at = '2025-01-01 22:15:00+00' WHERE id = :id"), {"id": activity_id})
        row = db.execute(text("SELECT creation_day, status, activity_count, completed_count FROM v_activity_statistics")).one()
        assert (str(row.creation_day), row.status, row.activity_count, row.completed_count) == ("2025-01-02", "completed", 1, 1)


def test_postgresql_p0_constraints(postgres_engine, populated):
    activity_id, host_id, requests = populated
    checks = (
        ("UPDATE users SET email = 'P0@EXAMPLE.TEST' WHERE id = :id", host_id, "23514"),
        ("UPDATE users SET email = 'p1@example.test' WHERE id = :id", host_id, "23505"),
        ("UPDATE activities SET latitude = 49 WHERE id = :id", activity_id, "23514"),
        ("UPDATE activities SET budget = -0.01 WHERE id = :id", activity_id, "23514"),
        ("UPDATE activities SET status = 'cancelled' WHERE id = :id", activity_id, "23514"),
        ("UPDATE join_requests SET end_reason = 'left' WHERE id = :id", requests[0], "23514"),
        ("INSERT INTO join_requests (activity_id, user_id, status, message, created_at) "
         "SELECT activity_id, user_id, status, message, created_at FROM join_requests WHERE id = :id",
         requests[0], "23505"),
    )
    with Session(postgres_engine) as db:
        for statement, target, state in checks:
            with pytest.raises(IntegrityError) as error, db.begin_nested():
                db.execute(text(statement), {"id": target})
            assert error.value.orig.sqlstate == state
