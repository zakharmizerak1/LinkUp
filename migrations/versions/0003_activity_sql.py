"""Add PostgreSQL views and reusable numeric functions."""

from alembic import op

revision = "0003_activity_sql"
down_revision = "0002_core_p0"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE VIEW v_activity_capacity AS
        SELECT a.id AS activity_id, a.max_participants,
               1 + COALESCE(j.accepted, 0) AS participant_count,
               a.max_participants - 1 - COALESCE(j.accepted, 0) AS spots_left
        FROM activities a
        LEFT JOIN (
            SELECT activity_id, count(*) AS accepted
            FROM join_requests
            WHERE status = 'accepted' AND ended_at IS NULL
            GROUP BY activity_id
        ) j ON j.activity_id = a.id
    """)
    op.execute("""
        CREATE VIEW v_activity_statistics AS
        SELECT category_id, (created_at AT TIME ZONE 'Europe/Kyiv')::date AS creation_day,
               status, count(*) AS activity_count,
               count(*) FILTER (WHERE status = 'completed') AS completed_count
        FROM activities
        GROUP BY category_id, (created_at AT TIME ZONE 'Europe/Kyiv')::date, status
    """)
    op.execute("""
        CREATE FUNCTION jaccard_percent(common_count bigint, union_count bigint)
        RETURNS numeric LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE
        AS $function$
            SELECT CASE
                WHEN common_count < 0 OR union_count < common_count THEN NULL
                WHEN union_count = 0 THEN 0::numeric
                ELSE 100.0 * common_count / union_count
            END
        $function$
    """)
    op.execute("""
        CREATE FUNCTION distance_km(lat1 double precision, lon1 double precision,
                                    lat2 double precision, lon2 double precision)
        RETURNS double precision LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE
        AS $function$
            SELECT CASE WHEN lat1 BETWEEN -90 AND 90 AND lat2 BETWEEN -90 AND 90
                         AND lon1 BETWEEN -180 AND 180 AND lon2 BETWEEN -180 AND 180
                THEN 12742.0 * asin(sqrt(least(1.0, greatest(0.0,
                    power(sin(radians(lat2 - lat1) / 2), 2)
                    + cos(radians(lat1)) * cos(radians(lat2))
                    * power(sin(radians(lon2 - lon1) / 2), 2)
                ))))
            END
        $function$
    """)


def downgrade():
    op.execute("DROP FUNCTION distance_km(double precision, double precision, double precision, double precision)")
    op.execute("DROP FUNCTION jaccard_percent(bigint, bigint)")
    op.execute("DROP VIEW v_activity_statistics")
    op.execute("DROP VIEW v_activity_capacity")
