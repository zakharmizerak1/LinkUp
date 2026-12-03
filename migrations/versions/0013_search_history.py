"""Search history (FR-022): opt-in, owner-only, at most 20 entries per search kind.

`user_profiles.search_history_enabled` defaults to false for every account. Criteria are stored as a
canonical JSON string without coordinates; UNIQUE (user_id, kind, criteria) turns a repeated search
into a timestamp update. The API trims to 20 rows in the same transaction as the insert.
"""

import sqlalchemy as sa
from alembic import op

revision = "0013_search_history"
down_revision = "0012_profile_photos"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("user_profiles", sa.Column("search_history_enabled", sa.Boolean(), nullable=False,
                                             server_default=sa.text("false")))
    op.create_table(
        "search_history",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("criteria", sa.Text, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "kind", "criteria", name="uq_search_history_criteria"),
        sa.CheckConstraint("kind IN ('people','activities')", name="ck_search_history_kind"),
        sa.CheckConstraint("length(criteria) BETWEEN 2 AND 2000", name="ck_search_history_criteria"),
    )
    op.create_index("ix_search_history_recent", "search_history", ["user_id", "kind", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_search_history_recent", table_name="search_history")
    op.drop_table("search_history")
    op.drop_column("user_profiles", "search_history_enabled")
