"""Profile photos (FR-014, Q03): one avatar and up to five gallery photos per user.

Files live outside the database (LINKUP_MEDIA_DIR); the table keeps only metadata and a random storage key.
The slot rules are database constraints, so concurrent uploads can never exceed the limit: the avatar takes
position 0, gallery photos positions 0..4, and (user_id, kind, position) is unique.
"""

import sqlalchemy as sa
from alembic import op

revision = "0012_profile_photos"
down_revision = "0011_email_verification"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "profile_photos",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column("position", sa.Integer, nullable=False),
        sa.Column("storage_key", sa.String(32), nullable=False, unique=True),
        sa.Column("width", sa.Integer, nullable=False),
        sa.Column("height", sa.Integer, nullable=False),
        sa.Column("byte_size", sa.Integer, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "kind", "position", name="uq_profile_photos_slot"),
        sa.CheckConstraint("(kind = 'avatar' AND position = 0) OR (kind = 'gallery' AND position BETWEEN 0 AND 4)",
                           name="ck_profile_photos_slot"),
        sa.CheckConstraint("width BETWEEN 1 AND 4096 AND height BETWEEN 1 AND 4096 AND byte_size BETWEEN 1 AND 16777216",
                           name="ck_profile_photos_size"),
        sa.CheckConstraint("length(storage_key) = 32", name="ck_profile_photos_key"),
    )


def downgrade() -> None:
    op.drop_table("profile_photos")
