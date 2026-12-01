"""Complete profile data and add reverse lookup indexes for people search."""

from alembic import op
import sqlalchemy as sa

revision = "0005_profiles_onboarding"
down_revision = "0004_listing_indexes"
branch_labels = None
depends_on = None


def upgrade():
    for table in ("categories", "interests"):
        op.add_column(table, sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()))
    for column in ("onboarding_completed", "show_gender", "show_goals", "show_preferences", "show_photos"):
        op.add_column("user_profiles", sa.Column(column, sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_check_constraint("ck_profiles_completed_birth_date", "user_profiles",
                               "NOT onboarding_completed OR birth_date IS NOT NULL")
    op.create_index("ix_user_interests_interest_user", "user_interests", ["interest_id", "user_id"])
    op.create_index("ix_user_goals_goal_user", "user_goals", ["goal_id", "user_id"])
    op.create_index("ix_user_preferred_categories_category_user", "user_preferred_categories", ["category_id", "user_id"])


def downgrade():
    op.drop_index("ix_user_preferred_categories_category_user", table_name="user_preferred_categories")
    op.drop_index("ix_user_goals_goal_user", table_name="user_goals")
    op.drop_index("ix_user_interests_interest_user", table_name="user_interests")
    op.drop_constraint("ck_profiles_completed_birth_date", "user_profiles", type_="check")
    for column in ("show_photos", "show_preferences", "show_goals", "show_gender", "onboarding_completed"):
        op.drop_column("user_profiles", column)
    for table in ("interests", "categories"):
        op.drop_column(table, "archived")
