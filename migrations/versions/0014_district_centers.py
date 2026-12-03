"""Public district centres for the map and radius search (FR-029, FR-019 within ADR-008).

Strangers never receive exact meeting coordinates. The district of a plan is already public, so its
approximate centre may place the plan on the map and in radius search; hosts and accepted participants
keep the exact point. Known Lviv districts get their centre here; other rows stay NULL (no map point).
"""

import sqlalchemy as sa
from alembic import op

revision = "0014_district_centers"
down_revision = "0013_search_history"
branch_labels = None
depends_on = None

CENTERS = {
    "Галицький": (49.841, 24.031), "Залізничний": (49.835, 23.970), "Личаківський": (49.837, 24.070),
    "Сихівський": (49.795, 24.055), "Франківський": (49.820, 24.005), "Шевченківський": (49.865, 24.020),
}


def upgrade() -> None:
    op.add_column("districts", sa.Column("center_lat", sa.Float(53)))
    op.add_column("districts", sa.Column("center_lon", sa.Float(53)))
    op.create_check_constraint(
        "ck_districts_center", "districts",
        "(center_lat IS NULL AND center_lon IS NULL) OR (center_lat BETWEEN -90 AND 90 AND center_lon BETWEEN -180 AND 180)")
    update = sa.text("UPDATE districts SET center_lat = :lat, center_lon = :lon WHERE name = :name")
    for name, (lat, lon) in CENTERS.items():
        op.execute(update.bindparams(name=name, lat=lat, lon=lon))


def downgrade() -> None:
    op.drop_constraint("ck_districts_center", "districts", type_="check")
    op.drop_column("districts", "center_lon")
    op.drop_column("districts", "center_lat")
