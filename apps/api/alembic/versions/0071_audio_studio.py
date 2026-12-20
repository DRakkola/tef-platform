"""Keep studio edits separate from approved listening material."""

import sqlalchemy as sa
from alembic import op

revision = "0071_audio_studio"
down_revision = "0070_private_auth_trigger"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "listening_studios",
        sa.Column(
            "stimulus_id",
            sa.Uuid(),
            sa.ForeignKey("stimuli.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("script", sa.JSON(), nullable=False),
        sa.Column("resources", sa.JSON(), nullable=False),
    )
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE listening_studios ENABLE ROW LEVEL SECURITY")
        op.execute("""DO $$ BEGIN IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='tef_local_app' AND rolbypassrls) THEN
        GRANT SELECT, INSERT, UPDATE, DELETE ON listening_studios TO tef_local_app;
        END IF; END $$""")


def downgrade() -> None:
    op.drop_table("listening_studios")
