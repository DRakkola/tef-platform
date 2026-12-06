"""Track the writing section used by each referral redemption."""

import sqlalchemy as sa

from alembic import op

revision = "0061_referral_writing_scopes"
down_revision = "0060_referral_redemptions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("learning_usage", sa.Column("referral_scope", sa.String(20), nullable=True))


def downgrade() -> None:
    op.drop_column("learning_usage", "referral_scope")
