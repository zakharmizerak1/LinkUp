from datetime import datetime, timezone
from decimal import Decimal
from sqlalchemy import String, Integer, Text, Boolean, LargeBinary, ForeignKey, UniqueConstraint, CheckConstraint, Table, Column, Date, Time, Numeric, Float, Index, text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .database import Base, UTCDateTime
from . import engagement_schema
from . import social_schema  # Register internal social tables in Base.metadata.

def utc_now(): return datetime.now(timezone.utc).replace(tzinfo=None)

user_interests = Table(
    "user_interests", Base.metadata,
    Column("user_id", ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("interest_id", ForeignKey("interests.id", ondelete="CASCADE"), primary_key=True),
    Index("ix_user_interests_interest_user", "interest_id", "user_id"),
)

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="user", server_default="user")
    token_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    city: Mapped[str] = mapped_column(String(100), default="")
    bio: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)
    # FR-044 / AUTH-12: заблокований адміністратором акаунт не входить і втрачає сесії.
    status: Mapped[str] = mapped_column(String(16), default="active", server_default="active")
    # FR-006 / Q02: вхід дозволено лише з підтвердженою адресою; NULL — лист ще не підтверджено.
    email_verified_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    __table_args__ = (
        CheckConstraint("email = lower(trim(email))", name="ck_users_email_normalized"),
        CheckConstraint("status IN ('active','suspended')", name="ck_users_status"),
    )
    interests: Mapped[list["Interest"]] = relationship(secondary=user_interests, back_populates="users")
    activities: Mapped[list["Activity"]] = relationship(back_populates="host")
    sent_messages: Mapped[list["Message"]] = relationship(back_populates="sender")

class Category(Base):
    __tablename__ = "categories"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    archived: Mapped[bool] = mapped_column(server_default=text("false"))
    activities: Mapped[list["Activity"]] = relationship(back_populates="category")

class Interest(Base):
    __tablename__ = "interests"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    archived: Mapped[bool] = mapped_column(server_default=text("false"))
    users: Mapped[list[User]] = relationship(secondary=user_interests, back_populates="interests")

class Activity(Base):
    __tablename__ = "activities"
    id: Mapped[int] = mapped_column(primary_key=True)
    host_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"), index=True)
    title: Mapped[str] = mapped_column(String(140))
    description: Mapped[str] = mapped_column(Text, default="")
    city: Mapped[str] = mapped_column(String(100), index=True)
    location: Mapped[str] = mapped_column(String(160), default="")
    starts_at: Mapped[datetime] = mapped_column(UTCDateTime(), index=True)
    max_participants: Mapped[int] = mapped_column(Integer, default=4)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)
    district_id: Mapped[int | None] = mapped_column(ForeignKey("districts.id", name="fk_activities_district", ondelete="RESTRICT"))
    budget: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    latitude: Mapped[float | None] = mapped_column(Float(53))
    longitude: Mapped[float | None] = mapped_column(Float(53))
    age_min: Mapped[int | None]
    age_max: Mapped[int | None]
    activity_format: Mapped[str | None] = mapped_column(String(32))
    photo_key: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), server_default="open")
    moderation_hidden: Mapped[bool] = mapped_column(server_default=text("false"))
    visibility: Mapped[str] = mapped_column(String(16), server_default='public')
    closed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    host: Mapped[User] = relationship(back_populates="activities")
    category: Mapped[Category] = relationship(back_populates="activities")
    requests: Mapped[list["JoinRequest"]] = relationship(back_populates="activity", cascade="all, delete-orphan")
    conversation: Mapped["Conversation | None"] = relationship(back_populates="activity", cascade="all, delete-orphan", uselist=False)
    __table_args__ = (
        CheckConstraint("visibility IN ('public','private')", name="ck_activities_visibility"),
        CheckConstraint("max_participants >= 2", name="ck_activity_min_people"),
        CheckConstraint("status IN ('open','completed','cancelled') AND ((status = 'open') = (closed_at IS NULL))", name="ck_activities_lifecycle"),
        CheckConstraint("budget BETWEEN 0 AND 9999999999.99", name="ck_activities_budget"),
        CheckConstraint("(latitude IS NULL AND longitude IS NULL) OR (latitude IS NOT NULL AND longitude IS NOT NULL AND latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180)", name="ck_activities_coordinates"),
        CheckConstraint("(age_min IS NULL OR age_min BETWEEN 0 AND 150) AND (age_max IS NULL OR age_max BETWEEN 0 AND 150) AND (age_min IS NULL OR age_max IS NULL OR age_min <= age_max)", name="ck_activities_ages"),
        Index("ix_activities_open_time", "starts_at", "id",
              postgresql_where=text("status = 'open'"), sqlite_where=text("status = 'open'")),
        Index("ix_activities_catalog", "category_id", "starts_at", "id",
              postgresql_where=text("status = 'open'"), sqlite_where=text("status = 'open'")),
    )

class JoinRequest(Base):
    __tablename__ = "join_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    activity_id: Mapped[int] = mapped_column(ForeignKey("activities.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    message: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)
    resolved_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    ended_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    end_reason: Mapped[str | None] = mapped_column(String(16))
    activity: Mapped[Activity] = relationship(back_populates="requests")

    @property
    def effective_status(self) -> str:
        return self.end_reason or self.status

    user: Mapped[User] = relationship()
    __table_args__ = (UniqueConstraint("activity_id", "user_id", name="uq_request_activity_user"),
                      CheckConstraint("status IN ('pending','accepted','rejected')", name="ck_request_status"),
                      CheckConstraint("(ended_at IS NULL AND end_reason IS NULL) OR (ended_at IS NOT NULL AND end_reason IS NOT NULL AND ((status = 'accepted' AND end_reason IN ('left','removed')) OR (status = 'pending' AND end_reason IN ('withdrawn','closed'))))", name="ck_requests_end"),
                      Index("ix_join_requests_user_created", "user_id", "created_at", "id"),
                      Index("ix_join_requests_active_accepted", "activity_id", "user_id",
                            postgresql_where=text("status = 'accepted' AND ended_at IS NULL"),
                            sqlite_where=text("status = 'accepted' AND ended_at IS NULL")))

class Conversation(Base):
    __tablename__ = "conversations"
    id: Mapped[int] = mapped_column(primary_key=True)
    activity_id: Mapped[int] = mapped_column(ForeignKey("activities.id", ondelete="CASCADE"), unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)
    activity: Mapped[Activity] = relationship(back_populates="conversation")
    messages: Mapped[list["Message"]] = relationship(back_populates="conversation", cascade="all, delete-orphan", order_by="Message.created_at")

class Message(Base):
    __tablename__ = "messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), index=True)
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)
    conversation: Mapped[Conversation] = relationship(back_populates="messages")
    sender: Mapped[User] = relationship(back_populates="sent_messages")
    __table_args__ = (CheckConstraint("length(body) BETWEEN 1 AND 2000", name="ck_message_body_length"),)

districts = Table(
    "districts", Base.metadata,
    Column("id", Integer, primary_key=True),
    Column("name", String(80), nullable=False, unique=True),
    # FR-029: публічний приблизний центр району. Стороннім карта й радіусний пошук показують план
    # лише на рівні району (район уже публічний за ADR-008), точні координати — тільки учасникам.
    Column("center_lat", Float(53)),
    Column("center_lon", Float(53)),
    CheckConstraint("(center_lat IS NULL AND center_lon IS NULL) OR (center_lat BETWEEN -90 AND 90 AND center_lon BETWEEN -180 AND 180)",
                    name="ck_districts_center"),
)

DISTRICT_CENTERS = {
    # Приблизні загальновідомі центри районів Львова (публічні дані, не адреси планів).
    "Галицький": (49.841, 24.031), "Залізничний": (49.835, 23.970), "Личаківський": (49.837, 24.070),
    "Сихівський": (49.795, 24.055), "Франківський": (49.820, 24.005), "Шевченківський": (49.865, 24.020),
}


goals = Table(
    "goals", Base.metadata,
    Column("id", Integer, primary_key=True),
    Column("name", String(80), nullable=False, unique=True),
)

user_profiles = Table(
    "user_profiles", Base.metadata,
    Column("user_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("birth_date", Date),
    Column("gender", String(32)),
    Column("photo_key", Text),
    Column("show_age", Boolean, nullable=False, server_default=text("false")),
    Column("show_district", Boolean, nullable=False, server_default=text("false")),
    Column("show_interests", Boolean, nullable=False, server_default=text("true")),
    Column("show_history", Boolean, nullable=False, server_default=text("false")),
    Column("onboarding_completed", Boolean, nullable=False, server_default=text("false")),
    Column("show_gender", Boolean, nullable=False, server_default=text("false")),
    Column("show_goals", Boolean, nullable=False, server_default=text("false")),
    Column("show_preferences", Boolean, nullable=False, server_default=text("false")),
    Column("show_photos", Boolean, nullable=False, server_default=text("false")),
    # FR-022: історія пошуку лише за явною згодою; новий акаунт — вимкнено.
    Column("search_history_enabled", Boolean, nullable=False, server_default=text("false")),
    CheckConstraint("NOT onboarding_completed OR birth_date IS NOT NULL", name="ck_profiles_completed_birth_date"),
)

user_goals = Table(
    "user_goals", Base.metadata,
    Column("user_id", Integer, ForeignKey("user_profiles.user_id", ondelete="CASCADE"), primary_key=True),
    Column("goal_id", Integer, ForeignKey("goals.id", ondelete="RESTRICT"), primary_key=True),
    Index("ix_user_goals_goal_user", "goal_id", "user_id"),
)

user_preferences = Table(
    "user_preferences", Base.metadata,
    Column("user_id", Integer, ForeignKey("user_profiles.user_id", ondelete="CASCADE"), primary_key=True),
    Column("district_id", Integer, ForeignKey("districts.id", ondelete="RESTRICT"), index=True),
    Column("age_min", Integer),
    Column("age_max", Integer),
    Column("group_min", Integer),
    Column("group_max", Integer),
    Column("time_from", Time),
    Column("time_to", Time),
    Column("budget_max", Numeric(12, 2)),
    Column("activity_format", String(32)),
    CheckConstraint("(age_min IS NULL OR age_min BETWEEN 0 AND 150) AND (age_max IS NULL OR age_max BETWEEN 0 AND 150) AND (age_min IS NULL OR age_max IS NULL OR age_min <= age_max)", name="ck_preferences_ages"),
    CheckConstraint("(group_min IS NULL OR group_min BETWEEN 2 AND 100) AND (group_max IS NULL OR group_max BETWEEN 2 AND 100) AND (group_min IS NULL OR group_max IS NULL OR group_min <= group_max)", name="ck_preferences_group"),
    CheckConstraint("(time_from IS NULL) = (time_to IS NULL)", name="ck_preferences_time"),
    CheckConstraint("budget_max BETWEEN 0 AND 9999999999.99", name="ck_preferences_budget"),
)

user_preferred_categories = Table(
    "user_preferred_categories", Base.metadata,
    Column("user_id", Integer, ForeignKey("user_preferences.user_id", ondelete="CASCADE"), primary_key=True),
    Column("category_id", Integer, ForeignKey("categories.id", ondelete="RESTRICT"), primary_key=True),
    Index("ix_user_preferred_categories_category_user", "category_id", "user_id"),
)

sessions = Table(
    "sessions", Base.metadata,
    Column("id", Integer, primary_key=True),
    Column("user_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("token_digest", LargeBinary, nullable=False, unique=True),
    Column("issued_at", UTCDateTime(), nullable=False),
    Column("expires_at", UTCDateTime(), nullable=False),
    Column("revoked_at", UTCDateTime()),
    CheckConstraint("length(token_digest) = 32 AND expires_at > issued_at AND (revoked_at IS NULL OR revoked_at >= issued_at)", name="ck_sessions_validity"),
)

account_tokens = Table(
    "account_tokens", Base.metadata,
    Column("id", Integer, primary_key=True),
    Column("user_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("kind", String(16), nullable=False),
    Column("token_digest", LargeBinary, nullable=False, unique=True),
    Column("issued_at", UTCDateTime(), nullable=False),
    Column("expires_at", UTCDateTime(), nullable=False),
    Column("consumed_at", UTCDateTime()),
    CheckConstraint("kind IN ('reset','verify') AND length(token_digest) = 32 AND expires_at > issued_at AND (consumed_at IS NULL OR consumed_at >= issued_at)", name="ck_account_tokens_validity"),
    Index("ix_account_tokens_open", "user_id", "kind",
          postgresql_where=text("consumed_at IS NULL"), sqlite_where=text("consumed_at IS NULL")),
)

moderation_actions = Table(
    "moderation_actions", Base.metadata,
    Column("id", Integer, primary_key=True),
    Column("actor_id", Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
    Column("target_activity_id", Integer, ForeignKey("activities.id", ondelete="RESTRICT"), nullable=False, index=True),
    Column("action", String(24), nullable=False),
    Column("reason", Text),
    Column("created_at", UTCDateTime(), nullable=False),
    CheckConstraint("action = 'cancel_activity'", name="ck_moderation_action"),
    Index("ix_moderation_actions_created", "created_at", "id"),
)

rate_limit_hits = Table(
    "rate_limit_hits", Base.metadata,
    Column("bucket", String(32), primary_key=True),
    Column("key_digest", LargeBinary, primary_key=True),
    Column("window_start", UTCDateTime(), primary_key=True),
    Column("hits", Integer, nullable=False),
    CheckConstraint("length(key_digest) = 32 AND hits >= 0", name="ck_rate_limit_hits_valid"),
    Index("ix_rate_limit_hits_window", "window_start"),
)


# Журнал дій адміністратора з акаунтами (блокування й відновлення), окремо від модерації контенту.
account_actions = Table(
    "account_actions", Base.metadata,
    Column("id", Integer, primary_key=True),
    Column("actor_id", Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
    Column("user_id", Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
    Column("action", String(16), nullable=False),
    Column("reason", Text, nullable=False),
    Column("created_at", UTCDateTime(), nullable=False),
    CheckConstraint("action IN ('suspend','restore')", name="ck_account_actions_action"),
    CheckConstraint("length(trim(reason)) BETWEEN 1 AND 500", name="ck_account_actions_reason"),
    CheckConstraint("actor_id <> user_id", name="ck_account_actions_not_self"),
    Index("ix_account_actions_user", "user_id", "created_at"),
    Index("ix_account_actions_created", "created_at", "id"),
)


# FR-014 / Q03: аватар і до п'яти фото галереї. Межу кількості гарантує БД: позиції 0..4 і UNIQUE.
profile_photos = Table(
    "profile_photos", Base.metadata,
    Column("id", Integer, primary_key=True),
    Column("user_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
    Column("kind", String(8), nullable=False),
    Column("position", Integer, nullable=False),
    Column("storage_key", String(32), nullable=False, unique=True),
    Column("width", Integer, nullable=False),
    Column("height", Integer, nullable=False),
    Column("byte_size", Integer, nullable=False),
    Column("created_at", UTCDateTime(), nullable=False),
    UniqueConstraint("user_id", "kind", "position", name="uq_profile_photos_slot"),
    CheckConstraint("(kind = 'avatar' AND position = 0) OR (kind = 'gallery' AND position BETWEEN 0 AND 4)",
                    name="ck_profile_photos_slot"),
    CheckConstraint("width BETWEEN 1 AND 4096 AND height BETWEEN 1 AND 4096 AND byte_size BETWEEN 1 AND 16777216",
                    name="ck_profile_photos_size"),
    CheckConstraint("length(storage_key) = 32", name="ck_profile_photos_key"),
)


# FR-022: останні пошуки власника. Критерії — канонічний JSON без координат; UNIQUE дає дедуплікацію.
search_history = Table(
    "search_history", Base.metadata,
    Column("id", Integer, primary_key=True),
    Column("user_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
    Column("kind", String(16), nullable=False),
    Column("criteria", Text, nullable=False),
    Column("created_at", UTCDateTime(), nullable=False),
    UniqueConstraint("user_id", "kind", "criteria", name="uq_search_history_criteria"),
    CheckConstraint("kind IN ('people','activities')", name="ck_search_history_kind"),
    CheckConstraint("length(criteria) BETWEEN 2 AND 2000", name="ck_search_history_criteria"),
    Index("ix_search_history_recent", "user_id", "kind", "created_at"),
)
