"""Підключення до PostgreSQL через SQLAlchemy."""

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import DATABASE_URL

if not DATABASE_URL.startswith("postgresql"):
    raise RuntimeError("Задай DATABASE_URL для PostgreSQL, напр. postgresql+psycopg://user:password@host/db")

engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    """Залежність FastAPI: одна сесія БД на запит, яка завжди закривається."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
