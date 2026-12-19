"""Phase 2: exercise import taxonomy refinements and human review tracking.

Revision ID: 0043_exercise_import_taxonomy_refinements
Revises: 0042_exercise_import_staging
Create Date: 2026-10-17 01:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0043_exercise_import_taxonomy_refinements"
down_revision: str | None = "0042_exercise_import_staging"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"
    json_type = sa.JSON().with_variant(postgresql.JSONB, "postgresql")
    default_empty_array = sa.text("'[]'::jsonb") if is_postgres else sa.text("'[]'")

    if is_postgres:
        op.execute(
            "ALTER TABLE exercise_import_rows ADD COLUMN IF NOT EXISTS taxonomy_suggestions JSONB;"
        )
        op.execute(
            "ALTER TABLE exercise_import_rows ADD COLUMN IF NOT EXISTS approved_taxonomy JSONB;"
        )
        op.execute(
            f"ALTER TABLE exercise_import_rows ADD COLUMN IF NOT EXISTS taxonomy_issues JSONB NOT NULL DEFAULT {default_empty_array};"
        )
        op.execute(
            "ALTER TABLE exercise_import_rows ADD COLUMN IF NOT EXISTS is_human_reviewed BOOLEAN NOT NULL DEFAULT FALSE;"
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_exercise_import_rows_taxonomy_status ON exercise_import_rows(taxonomy_status);"
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_exercise_import_rows_human_reviewed ON exercise_import_rows(is_human_reviewed);"
        )
    else:
        with op.batch_alter_table("exercise_import_rows") as batch_op:
            batch_op.add_column(sa.Column("taxonomy_suggestions", json_type, nullable=True))
            batch_op.add_column(sa.Column("approved_taxonomy", json_type, nullable=True))
            batch_op.add_column(
                sa.Column(
                    "taxonomy_issues", json_type, nullable=False, server_default=default_empty_array
                )
            )
            batch_op.add_column(
                sa.Column(
                    "is_human_reviewed", sa.Boolean(), nullable=False, server_default=sa.text("0")
                )
            )
            batch_op.create_index("ix_exercise_import_rows_taxonomy_status", ["taxonomy_status"])
            batch_op.create_index("ix_exercise_import_rows_human_reviewed", ["is_human_reviewed"])


def downgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"

    if is_postgres:
        op.execute("DROP INDEX IF EXISTS ix_exercise_import_rows_human_reviewed;")
        op.execute("DROP INDEX IF EXISTS ix_exercise_import_rows_taxonomy_status;")
        op.execute("ALTER TABLE exercise_import_rows DROP COLUMN IF EXISTS is_human_reviewed;")
        op.execute("ALTER TABLE exercise_import_rows DROP COLUMN IF EXISTS taxonomy_issues;")
        op.execute("ALTER TABLE exercise_import_rows DROP COLUMN IF EXISTS approved_taxonomy;")
        op.execute("ALTER TABLE exercise_import_rows DROP COLUMN IF EXISTS taxonomy_suggestions;")
    else:
        with op.batch_alter_table("exercise_import_rows") as batch_op:
            batch_op.drop_index("ix_exercise_import_rows_human_reviewed")
            batch_op.drop_index("ix_exercise_import_rows_taxonomy_status")
            batch_op.drop_column("is_human_reviewed")
            batch_op.drop_column("taxonomy_issues")
            batch_op.drop_column("approved_taxonomy")
            batch_op.drop_column("taxonomy_suggestions")
