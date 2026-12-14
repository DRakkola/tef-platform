"""Versioned speaking scenarios, consent and immutable exam configuration."""

import sqlalchemy as sa

from alembic import op

revision = "0066_speaking_studio"
down_revision = "0065_learning_runtime_grants"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("speaking_evaluations") as batch:
        for key in (
            "fluency",
            "vocabulary",
            "grammar",
            "coherence",
            "pronunciation",
            "overall_score",
        ):
            batch.alter_column(key, existing_type=sa.Float(), nullable=True)
    op.create_table(
        "speaking_revisions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("item_id", sa.Uuid(), index=True, nullable=False),
        sa.Column("kind", sa.String(24), index=True, nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("published", sa.Boolean(), nullable=False),
        sa.Column("author_id", sa.Uuid(), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.UniqueConstraint("item_id", "version"),
    )
    op.add_column("speaking_exams", sa.Column("voice_plan", sa.JSON()))
    for name in ("consent_at", "replay_until"):
        op.add_column("speaking_exams", sa.Column(name, sa.DateTime(timezone=True)))
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE speaking_revisions ENABLE ROW LEVEL SECURITY")
        op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='tef_local_app' AND rolbypassrls AND has_table_privilege(oid,'public.speaking_exams','INSERT')) THEN
        GRANT SELECT,INSERT ON speaking_revisions TO tef_local_app;
        END IF; END $$""")


def downgrade():
    with op.batch_alter_table("speaking_evaluations") as batch:
        for key in (
            "fluency",
            "vocabulary",
            "grammar",
            "coherence",
            "pronunciation",
            "overall_score",
        ):
            batch.alter_column(key, existing_type=sa.Float(), nullable=False)
    for name in ("voice_plan", "consent_at", "replay_until"):
        op.drop_column("speaking_exams", name)
    op.drop_table("speaking_revisions")
