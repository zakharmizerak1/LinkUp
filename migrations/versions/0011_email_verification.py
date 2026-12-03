"""Email verification and password reset (FR-004, FR-006, Q02, SEC-007).

`users.email_verified_at` records proof of mailbox ownership; login requires it. Accounts created before
this revision are trusted as verified (their owners already sign in). `account_tokens` gains the kind
'verify' next to 'reset', plus a partial index for "open tokens of a user", which every new link uses to
invalidate the previous ones.
"""

import sqlalchemy as sa
from alembic import op

revision = "0011_email_verification"
down_revision = "0010_account_status"
branch_labels = None
depends_on = None

OLD_CHECK = "kind = 'reset' AND length(token_digest) = 32 AND expires_at > issued_at AND (consumed_at IS NULL OR consumed_at >= issued_at)"
NEW_CHECK = "kind IN ('reset','verify') AND length(token_digest) = 32 AND expires_at > issued_at AND (consumed_at IS NULL OR consumed_at >= issued_at)"


def upgrade() -> None:
    op.add_column("users", sa.Column("email_verified_at", sa.DateTime(timezone=True)))
    op.execute("UPDATE users SET email_verified_at = created_at")
    op.drop_constraint("ck_account_tokens_validity", "account_tokens", type_="check")
    op.create_check_constraint("ck_account_tokens_validity", "account_tokens", NEW_CHECK)
    op.create_index("ix_account_tokens_open", "account_tokens", ["user_id", "kind"],
                    postgresql_where=sa.text("consumed_at IS NULL"))


def downgrade() -> None:
    op.drop_index("ix_account_tokens_open", table_name="account_tokens")
    op.execute("DELETE FROM account_tokens WHERE kind <> 'reset'")
    op.drop_constraint("ck_account_tokens_validity", "account_tokens", type_="check")
    op.create_check_constraint("ck_account_tokens_validity", "account_tokens", OLD_CHECK)
    op.drop_column("users", "email_verified_at")
