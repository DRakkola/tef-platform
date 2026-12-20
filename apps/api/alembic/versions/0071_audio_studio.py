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
        # Supabase can grant new tables to browser roles by default.
        op.execute("REVOKE ALL ON public.listening_studios FROM PUBLIC")
        op.execute("""
        DO $$
        DECLARE target name;
        BEGIN
            FOR target IN SELECT rolname FROM pg_roles WHERE rolname IN ('anon', 'authenticated')
            LOOP
                EXECUTE format('REVOKE ALL ON public.listening_studios FROM %I', target);
            END LOOP;
            FOR target IN
                SELECT rolname FROM pg_roles
                WHERE rolname IN ('tef_local_app', 'tef_private_runtime')
                  AND rolbypassrls AND has_table_privilege(oid, 'public.stimuli', 'INSERT')
            LOOP
                EXECUTE format(
                    'GRANT SELECT, INSERT, UPDATE, DELETE ON public.listening_studios TO %I', target
                );
            END LOOP;
        END $$""")


def downgrade() -> None:
    op.drop_table("listening_studios")
