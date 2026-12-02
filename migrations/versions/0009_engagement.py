"""Persist notifications, read state, reviews and moderation."""
from alembic import op
from sqlalchemy import Boolean, DateTime, MetaData
from sqlalchemy import (CheckConstraint, Column, ForeignKey, Index, Integer, String,
                        Table, Text, UniqueConstraint, text)

revision = "0009_engagement"
down_revision = "0008_direct_chats"
branch_labels = None
depends_on = None

metadata = MetaData()
for name in ("users", "activities", "messages", "direct_messages", "direct_conversations", "conversations"):
    Table(name, metadata, Column("id", Integer, primary_key=True))

reviews = Table(
    "reviews", metadata,
    Column("id", Integer, primary_key=True),
    Column("activity_id", Integer, ForeignKey("activities.id", ondelete="RESTRICT"), nullable=False),
    Column("author_id", Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
    Column("subject_id", Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
    Column("rating", Integer, nullable=False),
    Column("body", Text),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("hidden_at", DateTime(timezone=True)),
    UniqueConstraint("activity_id", "author_id", "subject_id", name="uq_review_parties"),
    CheckConstraint("author_id <> subject_id AND rating BETWEEN 1 AND 5", name="ck_review_rating"),
    CheckConstraint("body IS NULL OR length(trim(body)) BETWEEN 1 AND 1000", name="ck_review_body"),
    Index("ix_reviews_subject", "subject_id", "hidden_at", "id"),
    Index("ix_reviews_author", "author_id"),
)

reports = Table(
    "reports", metadata,
    Column("id", Integer, primary_key=True),
    Column("author_id", Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
    Column("target_user_id", Integer, ForeignKey("users.id", ondelete="RESTRICT")),
    Column("target_activity_id", Integer, ForeignKey("activities.id", ondelete="RESTRICT")),
    Column("reason", Text, nullable=False),
    Column("status", String(16), nullable=False, server_default="open"),
    Column("created_at", DateTime(timezone=True), nullable=False),
    CheckConstraint("(target_user_id IS NULL) <> (target_activity_id IS NULL)", name="ck_reports_target"),
    CheckConstraint("target_user_id IS NULL OR author_id <> target_user_id", name="ck_reports_self"),
    CheckConstraint("status IN ('open','in_review','resolved','dismissed') AND length(trim(reason)) BETWEEN 1 AND 500",
                    name="ck_reports_status_reason"),
    Index("ix_reports_queue", "status", "id"),
    Index("ix_reports_owner", "author_id", "id"),
    Index("ix_reports_user", "target_user_id"),
    Index("ix_reports_activity", "target_activity_id"),
    Index("uq_open_report_user", "author_id", "target_user_id", unique=True,
          postgresql_where=text("status IN ('open','in_review') AND target_user_id IS NOT NULL"),
          sqlite_where=text("status IN ('open','in_review') AND target_user_id IS NOT NULL")),
    Index("uq_open_report_activity", "author_id", "target_activity_id", unique=True,
          postgresql_where=text("status IN ('open','in_review') AND target_activity_id IS NOT NULL"),
          sqlite_where=text("status IN ('open','in_review') AND target_activity_id IS NOT NULL")),
)

moderation_decisions = Table(
    "moderation_decisions", metadata,
    Column("id", Integer, primary_key=True),
    Column("actor_id", Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
    Column("report_id", Integer, ForeignKey("reports.id", ondelete="RESTRICT")),
    Column("review_id", Integer, ForeignKey("reviews.id", ondelete="RESTRICT")),
    Column("activity_id", Integer, ForeignKey("activities.id", ondelete="RESTRICT")),
    Column("action", String(24), nullable=False),
    Column("reason", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    CheckConstraint(
        "(report_id IS NOT NULL AND review_id IS NULL AND activity_id IS NULL AND action IN ('begin_report_review','resolve_report','dismiss_report')) OR "
        "(report_id IS NULL AND review_id IS NOT NULL AND activity_id IS NULL AND action IN ('hide_review','restore_review')) OR "
        "(report_id IS NULL AND review_id IS NULL AND activity_id IS NOT NULL AND action IN ('hide_activity','restore_activity'))",
        name="ck_moderation_decisions_target"),
    CheckConstraint("length(trim(reason)) BETWEEN 1 AND 500", name="ck_moderation_decisions_reason"),
    Index("ix_moderation_decisions_report", "report_id", "id"),
    Index("ix_moderation_decisions_created", "created_at", "id"),
)

notification_events = Table(
    "notification_events", metadata,
    Column("id", Integer, primary_key=True),
    Column("kind", String(32), nullable=False),
    Column("actor_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
    Column("activity_id", Integer, ForeignKey("activities.id", ondelete="CASCADE")),
    Column("group_message_id", Integer, ForeignKey("messages.id", ondelete="CASCADE"), unique=True),
    Column("direct_message_id", Integer, ForeignKey("direct_messages.id", ondelete="CASCADE"), unique=True),
    Column("review_id", Integer, ForeignKey("reviews.id", ondelete="CASCADE"), unique=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    CheckConstraint(
        "(kind IN ('friend_requested','friend_accepted','friend_rejected') AND activity_id IS NULL AND group_message_id IS NULL AND direct_message_id IS NULL AND review_id IS NULL) OR "
        "(kind IN ('join_requested','join_accepted','join_rejected','join_withdrawn','member_left','member_removed','invited','activity_updated','activity_cancelled','activity_completed') AND activity_id IS NOT NULL AND group_message_id IS NULL AND direct_message_id IS NULL AND review_id IS NULL) OR "
        "(kind = 'group_message' AND activity_id IS NULL AND group_message_id IS NOT NULL AND direct_message_id IS NULL AND review_id IS NULL) OR "
        "(kind = 'direct_message' AND activity_id IS NULL AND group_message_id IS NULL AND direct_message_id IS NOT NULL AND review_id IS NULL) OR "
        "(kind = 'review_received' AND activity_id IS NULL AND group_message_id IS NULL AND direct_message_id IS NULL AND review_id IS NOT NULL)",
        name="ck_notification_source"),
    Index("ix_notification_actor", "actor_id"),
    Index("ix_notification_activity", "activity_id"),
)

notifications = Table(
    "notifications", metadata,
    Column("event_id", Integer, ForeignKey("notification_events.id", ondelete="CASCADE"), primary_key=True),
    Column("recipient_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("read_at", DateTime(timezone=True)),
    Index("ix_notification_inbox", "recipient_id", "event_id"),
    Index("ix_notification_unread", "recipient_id", "event_id",
          postgresql_where=text("read_at IS NULL"), sqlite_where=text("read_at IS NULL")),
)

def read_state_table(name, conversation_table):
    return Table(
        name, metadata,
        Column("user_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        Column("conversation_id", Integer, ForeignKey(f"{conversation_table}.id", ondelete="CASCADE"), primary_key=True),
        Column("last_read_id", Integer, nullable=False),
        CheckConstraint("last_read_id > 0", name=f"ck_{name}_cursor"),
        Index(f"ix_{name}_conversation", "conversation_id"),
    )


group_read_states = read_state_table("group_read_states", "conversations")
direct_read_states = read_state_table("direct_read_states", "direct_conversations")

VIEWS = {
    "v_user_ratings": """SELECT subject_id, COUNT(*) AS review_count, AVG(rating) AS average_rating
FROM reviews WHERE hidden_at IS NULL GROUP BY subject_id""",
    "v_admin_category_totals": """SELECT c.id, c.name, COUNT(a.id) AS activities,
SUM(CASE WHEN a.status = 'completed' THEN 1 ELSE 0 END) AS completed
FROM categories c LEFT JOIN activities a ON a.category_id = c.id GROUP BY c.id, c.name""",
}

TABLES = (reviews, reports, moderation_decisions, notification_events, notifications,
          group_read_states, direct_read_states)


def upgrade():
    op.add_column("activities", Column("moderation_hidden", Boolean(), nullable=False, server_default=text("false")))
    for table in TABLES:
        table.create(op.get_bind())
    for name, query in VIEWS.items():
        op.execute(f"CREATE VIEW {name} AS {query}")


def downgrade():
    for name in VIEWS:
        op.execute(f"DROP VIEW {name}")
    for table in reversed(TABLES):
        table.drop(op.get_bind())
    op.drop_column("activities", "moderation_hidden")
