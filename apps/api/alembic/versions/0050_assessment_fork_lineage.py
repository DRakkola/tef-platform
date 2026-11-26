"""Preserve assessment draft lineage without modifying a published definition.

Revision ID: 0050_assessment_fork_lineage
Revises: 0049_bank_import_registry
"""

import sqlalchemy as sa

from alembic import op

revision = "0050_assessment_fork_lineage"
down_revision = "0049_bank_import_registry"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("assessments") as batch:
        batch.add_column(sa.Column("forked_from_id", sa.Uuid(), nullable=True))
        batch.create_foreign_key(
            "fk_assessment_fork_source",
            "assessments",
            ["forked_from_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        batch.create_index("ix_assessments_forked_from_id", ["forked_from_id"])


def downgrade() -> None:
    with op.batch_alter_table("assessments") as batch:
        batch.drop_index("ix_assessments_forked_from_id")
        batch.drop_constraint("fk_assessment_fork_source", type_="foreignkey")
        batch.drop_column("forked_from_id")
