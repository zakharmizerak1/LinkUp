from sqlalchemy import CheckConstraint, Column, ForeignKey, Index, Integer, String, Table

from .database import Base, UTCDateTime

metadata = Base.metadata

blocked_users = Table(
    "blocked_users", metadata,
    Column("blocker_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("blocked_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("created_at", UTCDateTime(), nullable=False),
    CheckConstraint("blocker_id <> blocked_id", name="ck_blocks_distinct"),
    Index("ix_blocks_reverse", "blocked_id", "blocker_id"),
)

friendships = Table(
    "friendships", metadata,
    Column("low_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("high_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("requested_by", Integer, nullable=False),
    Column("status", String(16), nullable=False),
    Column("updated_at", UTCDateTime(), nullable=False),
    CheckConstraint("low_id < high_id", name="ck_friendships_order"),
    CheckConstraint("requested_by IN (low_id, high_id)", name="ck_friendships_requester"),
    CheckConstraint("status IN ('pending','accepted','rejected','withdrawn','removed','blocked')",
                    name="ck_friendships_status"),
    Index("ix_friendships_reverse", "high_id", "low_id"),
)

favorites = Table(
    "favorites", metadata,
    Column("user_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("activity_id", Integer, ForeignKey("activities.id", ondelete="CASCADE"), primary_key=True),
    Column("created_at", UTCDateTime(), nullable=False),
    Index("ix_favorites_activity", "activity_id"),
)

activity_invitations = Table(
    "activity_invitations", metadata,
    Column("activity_id", Integer, ForeignKey("activities.id", ondelete="CASCADE"), primary_key=True),
    Column("invitee_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("created_at", UTCDateTime(), nullable=False),
    Column("revoked_at", UTCDateTime()),
    Index("ix_invitations_invitee", "invitee_id", "activity_id"),
)
