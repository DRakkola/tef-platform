"""Restore the Auth sync trigger with administrator-controlled role assignment."""

from sqlalchemy import text

from alembic import op

revision = "0070_private_auth_trigger"
down_revision = "0069_operations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    db = op.get_bind()
    if db.dialect.name != "postgresql":
        return
    # Plain PostgreSQL installations do not use Supabase Auth.
    if not db.scalar(text("SELECT to_regclass('auth.users') IS NOT NULL")):
        return
    definition = db.scalar(
        text("SELECT pg_get_functiondef('public.handle_new_auth_user()'::regprocedure)")
    )
    before = "UPPER(COALESCE(NEW.raw_user_meta_data->>'role', '')) = 'TEACHER'"
    after = "UPPER(COALESCE(NEW.raw_app_meta_data->>'role', '')) = 'TEACHER'"
    if before in definition:
        db.exec_driver_sql(definition.replace(before, after))
    elif after not in definition:
        raise ValueError("Unrecognized Auth role assignment")
    db.exec_driver_sql(
        "CREATE OR REPLACE TRIGGER on_auth_user_created AFTER INSERT OR UPDATE ON auth.users "
        "FOR EACH ROW EXECUTE FUNCTION public.handle_new_auth_user()"
    )
    db.exec_driver_sql(
        "REVOKE ALL ON FUNCTION public.handle_new_auth_user() FROM PUBLIC, anon, authenticated"
    )


def downgrade() -> None:
    raise RuntimeError("Retain trusted role assignment during an application rollback.")
