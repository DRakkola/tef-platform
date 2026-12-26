"""Keep reusable configurations separate from learner-specific form selections."""

import sqlalchemy as sa

from alembic import op

revision = "0076_assessment_forms"
down_revision = "0075_task_metadata"
branch_labels = None
depends_on = None

columns = (
    ("assessments", "template_config"),
    ("assessment_versions", "template_config"),
    ("attempts", "form_snapshot"),
)


def upgrade():
    for table, name in columns:
        op.add_column(table, sa.Column(name, sa.JSON(none_as_null=True), nullable=True))


def downgrade():
    for table, name in reversed(columns):
        op.drop_column(table, name)
