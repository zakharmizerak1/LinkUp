"""Add core P0 relations and preserve activity and participation history."""

from alembic import op
import sqlalchemy as sa

revision = "0002_core_p0"
down_revision = "0001_postgresql_baseline"
branch_labels = None
depends_on = None

BASELINE_TIMESTAMPS = {"users":["created_at"],"activities":["created_at","starts_at"],"join_requests":["created_at"],"conversations":["created_at"],"messages":["created_at"]}


def upgrade():
    for table, columns in BASELINE_TIMESTAMPS.items():
        for column in columns:
            op.alter_column(table, column, type_=sa.DateTime(timezone=True),
                            postgresql_using=f"{column} AT TIME ZONE 'UTC'")
    op.create_table(
        "districts",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(80), nullable=False, unique=True),
    )
    op.create_table(
        "goals",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(80), nullable=False, unique=True),
    )
    op.create_table(
        "user_profiles",
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("birth_date", sa.Date),
        sa.Column("gender", sa.String(32)),
        sa.Column("photo_key", sa.Text),
        sa.Column("show_age", sa.Boolean, nullable=False, server_default=sa.text("false")),
        sa.Column("show_district", sa.Boolean, nullable=False, server_default=sa.text("false")),
        sa.Column("show_interests", sa.Boolean, nullable=False, server_default=sa.text("true")),
        sa.Column("show_history", sa.Boolean, nullable=False, server_default=sa.text("false")),
    )
    op.create_table(
        "user_goals",
        sa.Column("user_id", sa.Integer, sa.ForeignKey("user_profiles.user_id", ondelete="CASCADE"), primary_key=True),
        sa.Column("goal_id", sa.Integer, sa.ForeignKey("goals.id", ondelete="RESTRICT"), primary_key=True),
    )
    op.create_table(
        "user_preferences",
        sa.Column("user_id", sa.Integer, sa.ForeignKey("user_profiles.user_id", ondelete="CASCADE"), primary_key=True),
        sa.Column("district_id", sa.Integer, sa.ForeignKey("districts.id", ondelete="RESTRICT"), index=True),
        sa.Column("age_min", sa.Integer),
        sa.Column("age_max", sa.Integer),
        sa.Column("group_min", sa.Integer),
        sa.Column("group_max", sa.Integer),
        sa.Column("time_from", sa.Time),
        sa.Column("time_to", sa.Time),
        sa.Column("budget_max", sa.Numeric(12, 2)),
        sa.Column("activity_format", sa.String(32)),
        sa.CheckConstraint("(age_min IS NULL OR age_min BETWEEN 0 AND 150) AND (age_max IS NULL OR age_max BETWEEN 0 AND 150) AND (age_min IS NULL OR age_max IS NULL OR age_min <= age_max)", name="ck_preferences_ages"),
        sa.CheckConstraint("(group_min IS NULL OR group_min BETWEEN 2 AND 100) AND (group_max IS NULL OR group_max BETWEEN 2 AND 100) AND (group_min IS NULL OR group_max IS NULL OR group_min <= group_max)", name="ck_preferences_group"),
        sa.CheckConstraint("(time_from IS NULL) = (time_to IS NULL)", name="ck_preferences_time"),
        sa.CheckConstraint("budget_max BETWEEN 0 AND 9999999999.99", name="ck_preferences_budget"),
    )
    op.create_table(
        "user_preferred_categories",
        sa.Column("user_id", sa.Integer, sa.ForeignKey("user_preferences.user_id", ondelete="CASCADE"), primary_key=True),
        sa.Column("category_id", sa.Integer, sa.ForeignKey("categories.id", ondelete="RESTRICT"), primary_key=True),
    )
    op.create_table(
        "sessions",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("token_digest", sa.LargeBinary, nullable=False, unique=True),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("length(token_digest) = 32 AND expires_at > issued_at AND (revoked_at IS NULL OR revoked_at >= issued_at)", name="ck_sessions_validity"),
    )
    op.create_table(
        "account_tokens",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("token_digest", sa.LargeBinary, nullable=False, unique=True),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("kind = 'reset' AND length(token_digest) = 32 AND expires_at > issued_at AND (consumed_at IS NULL OR consumed_at >= issued_at)", name="ck_account_tokens_validity"),
    )
    op.add_column("activities", sa.Column("district_id", sa.Integer(), sa.ForeignKey("districts.id", name="fk_activities_district", ondelete="RESTRICT")))
    op.add_column("activities", sa.Column("budget", sa.Numeric(12,2)))
    op.add_column("activities", sa.Column("latitude", sa.Float(53)))
    op.add_column("activities", sa.Column("longitude", sa.Float(53)))
    op.add_column("activities", sa.Column("age_min", sa.Integer()))
    op.add_column("activities", sa.Column("age_max", sa.Integer()))
    op.add_column("activities", sa.Column("activity_format", sa.String(32)))
    op.add_column("activities", sa.Column("photo_key", sa.Text()))
    op.add_column("activities", sa.Column("status", sa.String(16), nullable=False, server_default="open"))
    op.add_column("activities", sa.Column("closed_at", sa.DateTime(timezone=True)))
    op.add_column("join_requests", sa.Column("resolved_at", sa.DateTime(timezone=True)))
    op.add_column("join_requests", sa.Column("ended_at", sa.DateTime(timezone=True)))
    op.add_column("join_requests", sa.Column("end_reason", sa.String(16)))
    op.create_check_constraint("ck_users_email_normalized", "users", "email = lower(trim(email))")
    op.create_check_constraint("ck_activities_lifecycle", "activities", "status IN ('open','completed','cancelled') AND ((status = 'open') = (closed_at IS NULL))")
    op.create_check_constraint("ck_activities_budget", "activities", "budget BETWEEN 0 AND 9999999999.99")
    op.create_check_constraint("ck_activities_coordinates", "activities", "(latitude IS NULL AND longitude IS NULL) OR (latitude IS NOT NULL AND longitude IS NOT NULL AND latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180)")
    op.create_check_constraint("ck_activities_ages", "activities", "(age_min IS NULL OR age_min BETWEEN 0 AND 150) AND (age_max IS NULL OR age_max BETWEEN 0 AND 150) AND (age_min IS NULL OR age_max IS NULL OR age_min <= age_max)")
    op.create_check_constraint("ck_requests_end", "join_requests", "(ended_at IS NULL AND end_reason IS NULL) OR (ended_at IS NOT NULL AND end_reason IS NOT NULL AND ((status = 'accepted' AND end_reason IN ('left','removed')) OR (status = 'pending' AND end_reason IN ('withdrawn','closed'))))")
    op.create_index("ix_activities_catalog", "activities", ["category_id", "starts_at", "id"], postgresql_where=sa.text("status = 'open'"))
    op.create_index("ix_join_requests_active_accepted", "join_requests", ["activity_id", "user_id"], postgresql_where=sa.text("status = 'accepted' AND ended_at IS NULL"))
    op.create_table(
        "moderation_actions",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("actor_id", sa.Integer, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("target_activity_id", sa.Integer, sa.ForeignKey("activities.id", ondelete="RESTRICT"), nullable=False, index=True),
        sa.Column("action", sa.String(24), nullable=False),
        sa.Column("reason", sa.Text),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("action = 'cancel_activity'", name="ck_moderation_action"),
    )


def downgrade():
    op.drop_table("moderation_actions")
    op.drop_index("ix_activities_catalog", table_name="activities")
    op.drop_index("ix_join_requests_active_accepted", table_name="join_requests")
    op.drop_constraint("ck_users_email_normalized", "users", type_="check")
    op.drop_constraint("ck_activities_lifecycle", "activities", type_="check")
    op.drop_constraint("ck_activities_budget", "activities", type_="check")
    op.drop_constraint("ck_activities_coordinates", "activities", type_="check")
    op.drop_constraint("ck_activities_ages", "activities", type_="check")
    op.drop_constraint("ck_requests_end", "join_requests", type_="check")
    op.drop_column("activities", "closed_at")
    op.drop_column("activities", "status")
    op.drop_column("activities", "photo_key")
    op.drop_column("activities", "activity_format")
    op.drop_column("activities", "age_max")
    op.drop_column("activities", "age_min")
    op.drop_column("activities", "longitude")
    op.drop_column("activities", "latitude")
    op.drop_column("activities", "budget")
    op.drop_column("activities", "district_id")
    op.drop_column("join_requests", "end_reason")
    op.drop_column("join_requests", "ended_at")
    op.drop_column("join_requests", "resolved_at")
    for table in ("account_tokens", "sessions", "user_preferred_categories", "user_preferences", "user_goals", "user_profiles", "goals", "districts"):
        op.drop_table(table)
    for table, columns in BASELINE_TIMESTAMPS.items():
        for column in columns:
            op.alter_column(table, column, type_=sa.DateTime(),
                            postgresql_using=f"{column} AT TIME ZONE 'UTC'")
