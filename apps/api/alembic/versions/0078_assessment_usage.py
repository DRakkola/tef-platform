"""Keep nullable assessment terms and settlement facts beside the original debit."""

import sqlalchemy as sa

from alembic import op

revision = "0078_assessment_usage"
down_revision = "0077_assessment_confirmations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("learning_usage", sa.Column("assessment_terms", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("learning_usage", "assessment_terms")
