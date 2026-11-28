import os
from datetime import datetime, timezone
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./linkup.db")
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

class Base(DeclarativeBase):
    pass

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def utc_now():
    """Naive UTC timestamp for SQLite DATETIME columns."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def prepare_sqlite(database_engine=engine):
    """Keep the existing SQLite schema available for local use."""
    from .models import Activity, Conversation

    with database_engine.begin() as connection:
        Base.metadata.create_all(connection)
        user_columns = {column["name"] for column in inspect(connection).get_columns("users")}
        if "role" not in user_columns:
            connection.execute(text("ALTER TABLE users ADD COLUMN role VARCHAR(20) NOT NULL DEFAULT 'user'"))
        if "token_version" not in user_columns:
            connection.execute(text("ALTER TABLE users ADD COLUMN token_version INTEGER NOT NULL DEFAULT 0"))

    with Session(bind=database_engine) as session, session.begin():
        missing = select(Activity.id).where(~Activity.conversation.has())
        session.add_all(Conversation(activity_id=activity_id) for activity_id in session.scalars(missing))
