"""Add social relationships and activity visibility."""
from alembic import op
from sqlalchemy import CheckConstraint, Column, ForeignKey, Index, Integer, String, Table, DateTime, MetaData

revision = "0006_social_package"
down_revision = "0005_profiles_onboarding"
branch_labels = None
depends_on = None

metadata = MetaData()
Table("users", metadata, Column("id", Integer, primary_key=True))
Table("activities", metadata, Column("id", Integer, primary_key=True))

blocked_users = Table(
    "blocked_users", metadata,
    Column("blocker_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("blocked_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    CheckConstraint("blocker_id <> blocked_id", name="ck_blocks_distinct"),
    Index("ix_blocks_reverse", "blocked_id", "blocker_id"),
)

friendships = Table(
    "friendships", metadata,
    Column("low_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("high_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("requested_by", Integer, nullable=False),
    Column("status", String(16), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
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
    Column("created_at", DateTime(timezone=True), nullable=False),
    Index("ix_favorites_activity", "activity_id"),
)

activity_invitations = Table(
    "activity_invitations", metadata,
    Column("activity_id", Integer, ForeignKey("activities.id", ondelete="CASCADE"), primary_key=True),
    Column("invitee_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("revoked_at", DateTime(timezone=True)),
    Index("ix_invitations_invitee", "invitee_id", "activity_id"),
)

_tables = (blocked_users, friendships, favorites, activity_invitations)


def upgrade():
    op.add_column("activities", Column("visibility", String(16), nullable=False, server_default="public"))
    op.create_check_constraint("ck_activities_visibility", "activities", "visibility IN ('public','private')")
    for table in _tables:
        table.create(op.get_bind())


def downgrade():
    for table in reversed(_tables):
        table.drop(op.get_bind())
    op.drop_constraint("ck_activities_visibility", "activities", type_="check")
    op.drop_column("activities", "visibility")
