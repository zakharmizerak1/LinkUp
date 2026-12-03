import os
from datetime import datetime, timezone
from sqlalchemy import DateTime, TypeDecorator, create_engine, event, inspect, select, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .sqlite_math import distance_km, jaccard_percent

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./linkup.db")
def create_database_engine(url, **engine_options):
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    database_engine = create_engine(url, connect_args=connect_args, hide_parameters=True, **engine_options)
    if database_engine.dialect.name == "sqlite":
        @event.listens_for(database_engine, "connect")
        def enable_foreign_keys(connection, _record):
            connection.execute("PRAGMA foreign_keys=ON")
            connection.create_function("distance_km", 4, distance_km, deterministic=True)
            connection.create_function("jaccard_percent", 2, jaccard_percent, deterministic=True)
            connection.create_function("linkup_casefold", 1, str.casefold, deterministic=True)
    return database_engine


engine = create_database_engine(DATABASE_URL)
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
    from .engagement_schema import VIEWS
    from .models import Activity, Conversation, user_goals, user_interests, user_preferred_categories

    with database_engine.begin() as connection:
        Base.metadata.create_all(connection)
        user_columns = {column["name"] for column in inspect(connection).get_columns("users")}
        if "role" not in user_columns:
            connection.execute(text("ALTER TABLE users ADD COLUMN role VARCHAR(20) NOT NULL DEFAULT 'user'"))
        if "token_version" not in user_columns:
            connection.execute(text("ALTER TABLE users ADD COLUMN token_version INTEGER NOT NULL DEFAULT 0"))
        if "email_verified_at" not in user_columns:
            # Акаунти, створені до обов'язкового підтвердження email, лишаються робочими (як у міграції 0011).
            connection.execute(text("ALTER TABLE users ADD COLUMN email_verified_at DATETIME"))
            connection.execute(text("UPDATE users SET email_verified_at = created_at"))
        tokens_sql = connection.exec_driver_sql(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='account_tokens'").scalar() or ""
        if "kind = 'reset' AND" in tokens_sql and not connection.exec_driver_sql("SELECT 1 FROM account_tokens LIMIT 1").first():
            # Стара перевірка дозволяла лише 'reset'. Таблиця порожня (відновлення раніше не працювало),
            # тож її безпечно перестворити з новою перевіркою.
            connection.exec_driver_sql("DROP TABLE account_tokens")
            Base.metadata.tables["account_tokens"].create(connection)

        # Legacy SQLite files are upgraded additively; PostgreSQL uses Alembic.
        columns = {
            "users": {"status": "VARCHAR(16) NOT NULL DEFAULT 'active' CHECK (status IN ('active','suspended'))"},
            "categories": {"archived": "BOOLEAN NOT NULL DEFAULT FALSE"},
            "interests": {"archived": "BOOLEAN NOT NULL DEFAULT FALSE"},
            "user_profiles": {
                "onboarding_completed": "BOOLEAN NOT NULL DEFAULT FALSE "
                                        "CHECK (NOT onboarding_completed OR birth_date IS NOT NULL)",
                "show_gender": "BOOLEAN NOT NULL DEFAULT FALSE",
                "show_goals": "BOOLEAN NOT NULL DEFAULT FALSE",
                "show_preferences": "BOOLEAN NOT NULL DEFAULT FALSE",
                "show_photos": "BOOLEAN NOT NULL DEFAULT FALSE",
                "search_history_enabled": "BOOLEAN NOT NULL DEFAULT FALSE",
            },
            "activities": {
                "district_id": "INTEGER REFERENCES districts(id) ON DELETE RESTRICT",
                "budget": "NUMERIC(12,2)",
                "latitude": "FLOAT",
                "longitude": "FLOAT",
                "age_min": "INTEGER",
                "age_max": "INTEGER",
                "activity_format": "VARCHAR(32)",
                "photo_key": "TEXT",
                "status": "VARCHAR(16) DEFAULT 'open' NOT NULL",
                "moderation_hidden": "BOOLEAN NOT NULL DEFAULT FALSE",
                "visibility": "VARCHAR(16) NOT NULL DEFAULT 'public' CHECK (visibility IN ('public','private'))",
                "closed_at": "DATETIME",
            },
            "districts": {
                "center_lat": "FLOAT CHECK (center_lat BETWEEN -90 AND 90)",
                "center_lon": "FLOAT CHECK (center_lon BETWEEN -180 AND 180)",
            },
            "join_requests": {
                "resolved_at": "DATETIME",
                "ended_at": "DATETIME",
                "end_reason": "VARCHAR(16)",
            },
        }
        for table, definitions in columns.items():
            existing = {column["name"] for column in inspect(connection).get_columns(table)}
            for name, definition in definitions.items():
                if name not in existing:
                    connection.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")

        from .models import DISTRICT_CENTERS
        for name, (lat, lon) in DISTRICT_CENTERS.items():
            connection.execute(text("UPDATE districts SET center_lat = :lat, center_lon = :lon "
                                    "WHERE name = :name AND center_lat IS NULL"), {"lat": lat, "lon": lon, "name": name})

        for name, query in VIEWS.items():
            connection.exec_driver_sql(f"CREATE VIEW IF NOT EXISTS {name} AS {query}")

        for table in (user_goals, user_interests, user_preferred_categories):
            for index in table.indexes:
                index.create(connection, checkfirst=True)

    with Session(bind=database_engine) as session, session.begin():
        missing = select(Activity.id).where(~Activity.conversation.has())
        session.add_all(Conversation(activity_id=activity_id) for activity_id in session.scalars(missing))

def naive_utc(value):
    return value.astimezone(timezone.utc).replace(tzinfo=None) if value.tzinfo else value


def utc_isoformat(value):
    return naive_utc(value).isoformat() + "Z"


class UTCDateTime(TypeDecorator):
    """Store UTC instants while keeping the existing naive UTC application values."""

    impl = DateTime
    cache_ok = True

    def load_dialect_impl(self, dialect):
        return dialect.type_descriptor(DateTime(timezone=dialect.name == "postgresql"))

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        value = naive_utc(value)
        return value.replace(tzinfo=timezone.utc) if dialect.name == "postgresql" else value

    def process_result_value(self, value, dialect):
        return naive_utc(value) if value is not None else None
