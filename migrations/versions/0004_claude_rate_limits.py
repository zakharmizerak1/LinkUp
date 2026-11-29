"""Add shared fixed-window rate limit counters (SEC-009, SEC-010).

Owner: Claude Code (claude/design-security). Depends only on 0003_activity_sql.
If another revision also follows 0003_activity_sql, re-point the later-merged one's
down_revision to keep a single linear head.
"""

import sqlalchemy as sa
from alembic import op

revision = "0004_claude_rate_limits"
down_revision = "0003_activity_sql"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "rate_limit_hits",
        sa.Column("bucket", sa.String(32), primary_key=True),
        sa.Column("key_digest", sa.LargeBinary, primary_key=True),
        sa.Column("window_start", sa.DateTime(timezone=True), primary_key=True),
        sa.Column("hits", sa.Integer, nullable=False),
        sa.CheckConstraint("length(key_digest) = 32 AND hits >= 0", name="ck_rate_limit_hits_valid"),
    )
    op.create_index("ix_rate_limit_hits_window", "rate_limit_hits", ["window_start"])


def downgrade():
    op.drop_index("ix_rate_limit_hits_window", table_name="rate_limit_hits")
    op.drop_table("rate_limit_hits")
