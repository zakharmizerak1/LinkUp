"""Index ordered request history and the moderation log."""

from alembic import op
import sqlalchemy as sa

revision = "0004_listing_indexes"
down_revision = "0003_activity_sql"
branch_labels = None
depends_on = None


def upgrade():
    op.create_index("ix_activities_open_time", "activities", ["starts_at", "id"],
                    postgresql_where=sa.text("status = 'open'"))
    op.create_index("ix_join_requests_user_created", "join_requests", ["user_id", "created_at", "id"])
    op.create_index("ix_moderation_actions_created", "moderation_actions", ["created_at", "id"])


def downgrade():
    op.drop_index("ix_activities_open_time", table_name="activities")
    op.drop_index("ix_moderation_actions_created", table_name="moderation_actions")
    op.drop_index("ix_join_requests_user_created", table_name="join_requests")
