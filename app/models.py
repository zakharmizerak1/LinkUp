"""Моделі SQLAlchemy. Кожен клас відповідає таблиці з db/schema.sql.

Єдине джерело структури БД — SQL-файли в db/. Тут немає create_all(): моделі лише називають
наявні стовпці, щоб писати запити мовою Python з автоматичними параметрами (захист від SQL-ін'єкцій).
Довжини рядків, CHECK і правила ON DELETE описано лише в SQL і тут не повторюються.
"""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import BigInteger, Column, ForeignKey, Integer, Table
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class District(Base):
    __tablename__ = "districts"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    center_lat: Mapped[Decimal]
    center_lon: Mapped[Decimal]


class Category(Base):
    __tablename__ = "categories"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]


class Interest(Base):
    __tablename__ = "interests"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str]
    password_hash: Mapped[str]
    name: Mapped[str]
    birth_date: Mapped[date]
    district_id: Mapped[int | None] = mapped_column(ForeignKey("districts.id"))
    bio: Mapped[str] = mapped_column(default="")
    avatar_file: Mapped[str | None]
    role: Mapped[str] = mapped_column(default="user")
    is_blocked: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(server_default="now()")


# Таблиця зв'язку M:N без власних полів, тому достатньо Table, а не класу.
user_interests = Table(
    "user_interests",
    Base.metadata,
    Column("user_id", Integer, ForeignKey("users.id"), primary_key=True),
    Column("interest_id", Integer, ForeignKey("interests.id"), primary_key=True),
)


class Activity(Base):
    __tablename__ = "activities"
    id: Mapped[int] = mapped_column(primary_key=True)
    host_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"))
    district_id: Mapped[int] = mapped_column(ForeignKey("districts.id"))
    title: Mapped[str]
    description: Mapped[str] = mapped_column(default="")
    location: Mapped[str]
    latitude: Mapped[Decimal | None]
    longitude: Mapped[Decimal | None]
    starts_at: Mapped[datetime]
    max_participants: Mapped[int]
    status: Mapped[str] = mapped_column(default="open")
    created_at: Mapped[datetime] = mapped_column(server_default="now()")


class JoinRequest(Base):
    __tablename__ = "join_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    activity_id: Mapped[int] = mapped_column(ForeignKey("activities.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(default="pending")
    message: Mapped[str] = mapped_column(default="")
    created_at: Mapped[datetime] = mapped_column(server_default="now()")
    decided_at: Mapped[datetime | None]


class Friendship(Base):
    __tablename__ = "friendships"
    user_low_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    user_high_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    requested_by: Mapped[int]
    status: Mapped[str] = mapped_column(default="pending")
    created_at: Mapped[datetime] = mapped_column(server_default="now()")


class Message(Base):
    __tablename__ = "messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    recipient_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    body: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default="now()")
    read_at: Mapped[datetime | None]


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str]
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    activity_id: Mapped[int | None] = mapped_column(ForeignKey("activities.id"))
    created_at: Mapped[datetime] = mapped_column(server_default="now()")
    read_at: Mapped[datetime | None]


class UserSession(Base):
    __tablename__ = "sessions"
    token_hash: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    csrf_token: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default="now()")
    expires_at: Mapped[datetime]


class LoginAttempt(Base):
    __tablename__ = "login_attempts"
    id: Mapped[int] = mapped_column(primary_key=True)
    key_hash: Mapped[str]
    attempted_at: Mapped[datetime] = mapped_column(server_default="now()")


# Представлення з db/views.sql. Описуємо лише потрібні стовпці; змінювати їх не можна.
# count(*) у PostgreSQL повертає bigint, тому лічильники мають тип BigInteger.
activity_capacity = Table(
    "v_activity_capacity",
    Base.metadata,
    Column("activity_id", Integer, primary_key=True),
    Column("accepted_count", BigInteger),
    Column("free_places", BigInteger),
)

user_match = Table(
    "v_user_match",
    Base.metadata,
    Column("viewer_id", Integer, primary_key=True),
    Column("other_id", Integer, primary_key=True),
    Column("shared_count", BigInteger),
    Column("match_percent", Integer),  # у views.sql явно приведено до integer
)
