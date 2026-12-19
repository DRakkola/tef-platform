"""Phase 3: exercise import duplicate detection and commit tracking.

Revision ID: 0044_exercise_import_commit_duplicates
Revises: 0043_exercise_import_taxonomy_refinements
Create Date: 2026-10-17 02:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0044_exercise_import_commit_duplicates"
down_revision: str | None = "0043_exercise_import_taxonomy_refinements"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"
    json_type = sa.JSON().with_variant(postgresql.JSONB, "postgresql")
    default_empty_array = sa.text("'[]'::jsonb") if is_postgres else sa.text("'[]'")

    if is_postgres:
        # exercise_import_rows
        op.execute(
            "ALTER TABLE exercise_import_rows ADD COLUMN IF NOT EXISTS content_hash VARCHAR(64);"
        )
        op.execute(
            "ALTER TABLE exercise_import_rows ADD COLUMN IF NOT EXISTS duplicate_status VARCHAR(30) NOT NULL DEFAULT 'not_checked';"
        )
        op.execute(
            "ALTER TABLE exercise_import_rows ADD COLUMN IF NOT EXISTS duplicate_resolution VARCHAR(30);"
        )
        op.execute(
            f"ALTER TABLE exercise_import_rows ADD COLUMN IF NOT EXISTS duplicate_matches JSONB NOT NULL DEFAULT {default_empty_array};"
        )
        op.execute(
            "ALTER TABLE exercise_import_rows ADD COLUMN IF NOT EXISTS commit_status VARCHAR(30) NOT NULL DEFAULT 'uncommitted';"
        )
        op.execute("ALTER TABLE exercise_import_rows ADD COLUMN IF NOT EXISTS commit_error JSONB;")

        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_exercise_import_rows_content_hash ON exercise_import_rows(content_hash);"
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_exercise_import_rows_dup_status ON exercise_import_rows(duplicate_status);"
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_exercise_import_rows_commit_status ON exercise_import_rows(commit_status);"
        )

        # exercise_import_jobs
        op.execute(
            "ALTER TABLE exercise_import_jobs ADD COLUMN IF NOT EXISTS duplicate_summary JSONB;"
        )
    else:
        with op.batch_alter_table("exercise_import_rows") as batch_op:
            batch_op.add_column(sa.Column("content_hash", sa.String(length=64), nullable=True))
            batch_op.add_column(
                sa.Column(
                    "duplicate_status",
                    sa.String(length=30),
                    nullable=False,
                    server_default="not_checked",
                )
            )
            batch_op.add_column(
                sa.Column("duplicate_resolution", sa.String(length=30), nullable=True)
            )
            batch_op.add_column(
                sa.Column(
                    "duplicate_matches",
                    json_type,
                    nullable=False,
                    server_default=default_empty_array,
                )
            )
            batch_op.add_column(
                sa.Column(
                    "commit_status",
                    sa.String(length=30),
                    nullable=False,
                    server_default="uncommitted",
                )
            )
            batch_op.add_column(sa.Column("commit_error", json_type, nullable=True))
            batch_op.create_index("ix_exercise_import_rows_content_hash", ["content_hash"])
            batch_op.create_index("ix_exercise_import_rows_dup_status", ["duplicate_status"])
            batch_op.create_index("ix_exercise_import_rows_commit_status", ["commit_status"])

        with op.batch_alter_table("exercise_import_jobs") as batch_op:
            batch_op.add_column(sa.Column("duplicate_summary", json_type, nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"

    if is_postgres:
        op.execute("ALTER TABLE exercise_import_jobs DROP COLUMN IF EXISTS duplicate_summary;")
        op.execute("DROP INDEX IF EXISTS ix_exercise_import_rows_commit_status;")
        op.execute("DROP INDEX IF EXISTS ix_exercise_import_rows_dup_status;")
        op.execute("DROP INDEX IF EXISTS ix_exercise_import_rows_content_hash;")
        op.execute("ALTER TABLE exercise_import_rows DROP COLUMN IF EXISTS commit_error;")
        op.execute("ALTER TABLE exercise_import_rows DROP COLUMN IF EXISTS commit_status;")
        op.execute("ALTER TABLE exercise_import_rows DROP COLUMN IF EXISTS duplicate_matches;")
        op.execute("ALTER TABLE exercise_import_rows DROP COLUMN IF EXISTS duplicate_resolution;")
        op.execute("ALTER TABLE exercise_import_rows DROP COLUMN IF EXISTS duplicate_status;")
        op.execute("ALTER TABLE exercise_import_rows DROP COLUMN IF EXISTS content_hash;")
    else:
        with op.batch_alter_table("exercise_import_jobs") as batch_op:
            batch_op.drop_column("duplicate_summary")

        with op.batch_alter_table("exercise_import_rows") as batch_op:
            batch_op.drop_index("ix_exercise_import_rows_commit_status")
            batch_op.drop_index("ix_exercise_import_rows_dup_status")
            batch_op.drop_index("ix_exercise_import_rows_content_hash")
            batch_op.drop_column("commit_error")
            batch_op.drop_column("commit_status")
            batch_op.drop_column("duplicate_matches")
            batch_op.drop_column("duplicate_resolution")
            batch_op.drop_column("duplicate_status")
            batch_op.drop_column("content_hash")
