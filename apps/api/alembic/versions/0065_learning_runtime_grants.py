"""Grant the restricted API role access to practice and simulation records."""

from alembic import op

revision = "0065_learning_runtime_grants"
down_revision = "0064_learning_simulations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        DO $learning_grant$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM pg_roles
                WHERE rolname = 'tef_local_app'
                  AND rolbypassrls
                  AND has_table_privilege(oid, 'public.learning_practice_sessions', 'SELECT')
                  AND has_table_privilege(oid, 'public.learning_practice_sessions', 'INSERT')
            ) THEN
                GRANT SELECT, INSERT ON public.learning_quick_practice_launches TO tef_local_app;
                GRANT SELECT, INSERT, UPDATE ON public.learning_simulations,
                    public.learning_simulation_parts TO tef_local_app;
            END IF;
        END
        $learning_grant$;
    """)


def downgrade() -> None:
    op.execute("""
        DO $learning_revoke$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'tef_local_app') THEN
                REVOKE SELECT, INSERT ON public.learning_quick_practice_launches FROM tef_local_app;
                REVOKE SELECT, INSERT, UPDATE ON public.learning_simulations,
                    public.learning_simulation_parts FROM tef_local_app;
            END IF;
        END
        $learning_revoke$;
    """)
