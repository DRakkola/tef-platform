"""Persist the student-selected diagnostic format across refreshes and claims."""

import sqlalchemy as sa

from alembic import op

revision = "0072_diagnostic_format"
down_revision = "0071_audio_studio"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("attempts", sa.Column("diagnostic_format", sa.String(8), nullable=True))


def downgrade() -> None:
    op.drop_column("attempts", "diagnostic_format")
