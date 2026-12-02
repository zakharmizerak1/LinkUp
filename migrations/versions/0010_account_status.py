"""Account suspension (FR-044, AUTH-12): users.status and an audit table for admin account actions.

A suspended account cannot sign in, and its sessions are revoked by the API in the same transaction
as the audit row. Moderation decisions keep their own exactly-one-target CHECK, so account actions
live in a separate table instead of widening that constraint.
"""

import sqlalchemy as sa
from alembic import op

revision = "0010_account_status"
down_revision = "0009_engagement"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("status", sa.String(16), nullable=False, server_default="active"))
    op.create_check_constraint("ck_users_status", "users", "status IN ('active','suspended')")
    op.create_table(
        "account_actions",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("actor_id", sa.Integer, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("action", sa.String(16), nullable=False),
        sa.Column("reason", sa.Text, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("action IN ('suspend','restore')", name="ck_account_actions_action"),
        sa.CheckConstraint("length(trim(reason)) BETWEEN 1 AND 500", name="ck_account_actions_reason"),
        sa.CheckConstraint("actor_id <> user_id", name="ck_account_actions_not_self"),
    )
    op.create_index("ix_account_actions_user", "account_actions", ["user_id", "created_at"])
    op.create_index("ix_account_actions_created", "account_actions", ["created_at", "id"])


def downgrade() -> None:
    op.drop_index("ix_account_actions_created", table_name="account_actions")
    op.drop_index("ix_account_actions_user", table_name="account_actions")
    op.drop_table("account_actions")
    op.drop_constraint("ck_users_status", "users", type_="check")
    op.drop_column("users", "status")
