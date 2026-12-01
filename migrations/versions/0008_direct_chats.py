"""Persist direct chats independently of activity group chats."""

from alembic import op
from sqlalchemy import (CheckConstraint, Column, DateTime, ForeignKey, ForeignKeyConstraint,
                        Index, Integer, MetaData, Table, Text, UniqueConstraint)

revision = "0008_direct_chats"
down_revision = "0007_merge_social_security"
branch_labels = None
depends_on = None

metadata = MetaData()
Table("users", metadata, Column("id", Integer, primary_key=True))
Table("friendships", metadata, Column("low_id", Integer, primary_key=True),
      Column("high_id", Integer, primary_key=True))

direct_conversations = Table(
    "direct_conversations", metadata,
    Column("id", Integer, primary_key=True),
    Column("low_id", Integer, nullable=False),
    Column("high_id", Integer, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    ForeignKeyConstraint(["low_id", "high_id"], ["friendships.low_id", "friendships.high_id"],
                         ondelete="CASCADE", name="fk_direct_conversations_friendship"),
    UniqueConstraint("low_id", "high_id", name="uq_direct_conversations_pair"),
)

direct_messages = Table(
    "direct_messages", metadata,
    Column("id", Integer, primary_key=True),
    Column("conversation_id", Integer, ForeignKey("direct_conversations.id", ondelete="CASCADE"), nullable=False),
    Column("sender_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
    Column("body", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    CheckConstraint("length(body) BETWEEN 1 AND 2000", name="ck_direct_message_body"),
    Index("ix_direct_messages_history", "conversation_id", "created_at", "id"),
    Index("ix_direct_messages_sender", "sender_id"),
)


def upgrade():
    direct_conversations.create(op.get_bind())
    direct_messages.create(op.get_bind())


def downgrade():
    direct_messages.drop(op.get_bind())
    direct_conversations.drop(op.get_bind())
