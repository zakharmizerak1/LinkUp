import sqlite3
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import Base, create_database_engine, prepare_sqlite
from app.models import Category, Conversation, JoinRequest, User

HEAD = "0011_email_verification"


def test_postgresql_upgrade_check_and_downgrade(alembic_config):
    config = alembic_config
    connection = config.attributes["connection"]
    command.upgrade(config, "head")
    assert set(inspect(connection).get_table_names()) == set(Base.metadata.tables) | {"alembic_version"}
    connection.rollback()
    command.check(config)
    connection.rollback()

    with Session(bind=connection) as db:
        db.add(Category(name="Migration check"))
        db.commit()
        db.add(JoinRequest(activity_id=-1, user_id=-1))
        with pytest.raises(IntegrityError) as error:
            db.flush()
        assert error.value.orig.sqlstate == "23503"
        db.rollback()

    command.upgrade(config, "head")
    assert connection.scalar(select(Category.name)) == "Migration check"
    connection.rollback()
    command.downgrade(config, "base")
    assert set(inspect(connection).get_table_names()) == {"alembic_version"}
    connection.rollback()
    command.upgrade(config, "head")
    assert connection.scalar(select(Category.name)) is None


def test_sqlite_prepares_legacy_file_without_touching_existing_records(tmp_path):
    path = tmp_path / "legacy.db"
    migrations = Path(__file__).resolve().parents[1] / "migrations"
    with sqlite3.connect(path) as raw:
        raw.executescript((migrations / "001_initial.sql").read_text(encoding="utf-8"))
        raw.execute(
            "INSERT INTO users (name,email,password_hash,created_at) VALUES (?, ?, ?, ?)",
            ("Марта", "marta@example.test", "test-hash", "2025-01-01 00:00:00"),
        )
        raw.execute("INSERT INTO categories (name) VALUES ('Спорт')")
        raw.execute(
            "INSERT INTO activities "
            "(host_id,category_id,title,city,starts_at,max_participants,created_at) VALUES "
            "(1,1,'Тестова зустріч','Львів','2025-01-02 00:00:00',3,'2025-01-01 00:00:00')"
        )
    raw.close()

    engine = create_engine(f"sqlite:///{path.as_posix()}")
    try:
        prepare_sqlite(engine)
        prepare_sqlite(engine)
        with Session(bind=engine) as db:
            user = db.get(User, 1)
            assert (user.name, user.role, user.token_version) == ("Марта", "user", 0)
            assert [chat.activity_id for chat in db.scalars(select(Conversation))] == [1]
    finally:
        engine.dispose()


def test_sqlite_application_engine_enforces_foreign_keys_on_every_connection(tmp_path):
    from sqlalchemy import text

    engine = create_database_engine(f"sqlite:///{(tmp_path / 'foreign_keys.db').as_posix()}")
    try:
        prepare_sqlite(engine)
        with engine.connect() as first, engine.connect() as second:
            for connection in (first, second):
                assert connection.scalar(text("PRAGMA foreign_keys")) == 1
                with pytest.raises(IntegrityError):
                    connection.execute(text("INSERT INTO user_interests VALUES (404, 404)"))
                connection.rollback()
    finally:
        engine.dispose()


def test_migration_graph_has_a_single_head():
    """Integration risk: two 0004 revisions branch from 0003; the merge revision must join them."""
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    script = ScriptDirectory.from_config(Config("alembic.ini"))
    assert script.get_heads() == [HEAD]
    merge = script.get_revision("0005_merge_listing_rate_limits")
    assert set(merge.down_revision) == {"0004_listing_indexes", "0004_claude_rate_limits"}


@pytest.mark.parametrize("previous_head", ["0004_listing_indexes", "0004_claude_rate_limits", "0005_merge_listing_rate_limits", "0006_social_package", "0008_direct_chats", "0009_engagement"])
def test_postgresql_upgrades_from_either_previous_branch(alembic_config, previous_head):
    """A database deployed from main or from claude/design-security reaches the merged head."""
    config = alembic_config
    connection = config.attributes["connection"]
    command.upgrade(config, previous_head)
    connection.commit()
    command.upgrade(config, "head")
    connection.commit()
    assert set(inspect(connection).get_table_names()) == set(Base.metadata.tables) | {"alembic_version"}
    connection.rollback()
    command.check(config)
    connection.rollback()
    command.downgrade(config, "0003_activity_sql")
    connection.commit()
    assert "rate_limit_hits" not in inspect(connection).get_table_names()
    connection.rollback()
    command.upgrade(config, "head")
    connection.commit()
