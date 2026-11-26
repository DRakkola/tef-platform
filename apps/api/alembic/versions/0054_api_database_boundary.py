"""Keep application records behind FastAPI rather than the Supabase Data API.

Revision ID: 0054_api_database_boundary
Revises: 0053_student_learning_journey
"""

from alembic import context, op

revision = "0054_api_database_boundary"
down_revision = "0053_student_learning_journey"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if not context.is_offline_mode() and op.get_bind().dialect.name != "postgresql":
        return
    # FastAPI and Celery connect as the privileged application database role.
    # Browser clients use Supabase Auth only. They have no direct table access.
    op.execute("""
        DO $boundary$
        DECLARE
            application_table record;
            browser_role text;
        BEGIN
            FOR application_table IN
                SELECT c.relname
                FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                WHERE n.nspname='public' AND c.relkind IN ('r','p')
            LOOP
                EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', application_table.relname);
            END LOOP;
            REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC;
            REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM PUBLIC;
            ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM PUBLIC;
            ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM PUBLIC;
            FOR browser_role IN SELECT rolname FROM pg_roles WHERE rolname IN ('anon','authenticated')
            LOOP
                EXECUTE format('REVOKE ALL ON ALL TABLES IN SCHEMA public FROM %I', browser_role);
                EXECUTE format('REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM %I', browser_role);
                EXECUTE format('ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM %I', browser_role);
                EXECUTE format('ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM %I', browser_role);
            END LOOP;
            -- Trigger execution is preserved; direct RPC execution is unnecessary.
            IF to_regprocedure('public.handle_new_auth_user()') IS NOT NULL THEN
                REVOKE EXECUTE ON FUNCTION public.handle_new_auth_user() FROM PUBLIC;
                FOR browser_role IN SELECT rolname FROM pg_roles WHERE rolname IN ('anon','authenticated')
                LOOP
                    EXECUTE format('REVOKE EXECUTE ON FUNCTION public.handle_new_auth_user() FROM %I', browser_role);
                END LOOP;
            END IF;
        END
        $boundary$;
    """)


def downgrade() -> None:
    raise RuntimeError(
        "This security boundary cannot be removed automatically. "
        "Use a reviewed migration with explicit grants and ownership policies."
    )
