"""Unify exercise and skill taxonomy: add domain column to exercises and exercise_versions.

Revision ID: 0045_unify_exercise_domain_taxonomy
Revises: 0044_exercise_import_commit_duplicates
Create Date: 2026-10-17 03:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0045_unify_exercise_domain_taxonomy"
down_revision: str | None = "0044_exercise_import_commit_duplicates"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"

    # 1. Add domain column to exercises
    if is_postgres:
        op.execute("ALTER TABLE exercises ADD COLUMN IF NOT EXISTS domain VARCHAR(50);")
        op.execute(
            "UPDATE exercises SET domain = LOWER(category::text) WHERE domain IS NULL AND category IS NOT NULL;"
        )
        op.execute("UPDATE exercises SET domain = 'reading' WHERE domain IS NULL;")
        op.execute("ALTER TABLE exercises ALTER COLUMN domain SET NOT NULL;")
        op.execute("CREATE INDEX IF NOT EXISTS ix_exercises_domain ON exercises(domain);")
    else:
        with op.batch_alter_table("exercises") as batch_op:
            batch_op.add_column(
                sa.Column(
                    "domain", sa.String(50), nullable=False, server_default=sa.text("'reading'")
                )
            )
            batch_op.create_index("ix_exercises_domain", ["domain"])

    # 2. Add domain column to exercise_versions
    if is_postgres:
        op.execute("ALTER TABLE exercise_versions ADD COLUMN IF NOT EXISTS domain VARCHAR(50);")
        op.execute(
            "UPDATE exercise_versions SET domain = LOWER(category::text) WHERE domain IS NULL AND category IS NOT NULL;"
        )
        op.execute("UPDATE exercise_versions SET domain = 'reading' WHERE domain IS NULL;")
        op.execute("ALTER TABLE exercise_versions ALTER COLUMN domain SET NOT NULL;")
    else:
        with op.batch_alter_table("exercise_versions") as batch_op:
            batch_op.add_column(
                sa.Column(
                    "domain", sa.String(50), nullable=False, server_default=sa.text("'reading'")
                )
            )


def downgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"

    if is_postgres:
        op.execute("DROP INDEX IF EXISTS ix_exercises_domain;")
        op.execute("ALTER TABLE exercises DROP COLUMN IF EXISTS domain;")
        op.execute("ALTER TABLE exercise_versions DROP COLUMN IF EXISTS domain;")
    else:
        with op.batch_alter_table("exercises") as batch_op:
            batch_op.drop_index("ix_exercises_domain")
            batch_op.drop_column("domain")
        with op.batch_alter_table("exercise_versions") as batch_op:
            batch_op.drop_column("domain")
