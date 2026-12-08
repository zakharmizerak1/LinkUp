"""Підключення до PostgreSQL через SQLAlchemy."""

from datetime import datetime

from sqlalchemy import DateTime, create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import DATABASE_URL as CONFIGURED_URL


def with_psycopg_driver(url: str) -> str:
    """Хостинг видає адресу у форматі postgresql://; SQLAlchemy потрібен драйвер psycopg."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


DATABASE_URL = with_psycopg_driver(CONFIGURED_URL)

if not DATABASE_URL.startswith("postgresql"):
    raise RuntimeError("Задай DATABASE_URL для PostgreSQL, напр. postgresql+psycopg://user:password@host/db")

# connect_timeout: якщо база недоступна, запит отримує помилку за 5 с, а не висить хвилинами.
engine = create_engine(DATABASE_URL, pool_pre_ping=True, connect_args={"connect_timeout": 5})
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    # У схемі всі моменти часу мають тип timestamptz, тому datetime у моделях — з часовим поясом.
    type_annotation_map = {datetime: DateTime(timezone=True)}


def get_db():
    """Залежність FastAPI: одна сесія БД на запит, яка завжди закривається."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
