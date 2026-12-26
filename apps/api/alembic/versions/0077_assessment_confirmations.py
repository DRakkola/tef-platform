"""Bind accepted quotes to their existing assessment or simulation."""

import sqlalchemy as sa

from alembic import op

revision = "0077_assessment_confirmations"
down_revision = "0076_assessment_forms"
branch_labels = None
depends_on = None


def upgrade():
    for table in ("attempts", "learning_simulations"):
        op.add_column(table, sa.Column("confirmation_id", sa.String(64), nullable=True))
        op.create_index(f"ix_{table}_confirmation_id", table, ["confirmation_id"], unique=True)


def downgrade():
    for table in ("learning_simulations", "attempts"):
        op.drop_index(f"ix_{table}_confirmation_id", table_name=table)
        op.drop_column(table, "confirmation_id")
