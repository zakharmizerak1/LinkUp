"""Merge the two 0004 heads: listing indexes (Codex) and shared rate limits (Claude).

Both revisions branch from 0003_activity_sql and touch disjoint objects, so the merge carries no
schema change. It exists only to restore a single linear head without rewriting published
revisions.

Revision ID: 0005_merge_listing_rate_limits
Revises: 0004_listing_indexes, 0004_claude_rate_limits
"""

revision = "0005_merge_listing_rate_limits"
down_revision = ("0004_listing_indexes", "0004_claude_rate_limits")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
