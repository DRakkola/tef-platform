"""Assign privileged auth roles only from administrator-controlled metadata.

Revision ID: 0055_trusted_auth_roles
Revises: 0054_api_database_boundary
"""

from alembic import context, op

revision = "0055_trusted_auth_roles"
down_revision = "0054_api_database_boundary"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if not context.is_offline_mode() and op.get_bind().dialect.name != "postgresql":
        return
    op.execute("""
        DO $roles$
        DECLARE definition text;
        BEGIN
            IF to_regprocedure('public.handle_new_auth_user()') IS NULL THEN
                RETURN;
            END IF;
            definition := pg_get_functiondef('public.handle_new_auth_user()'::regprocedure);
            IF position('raw_app_meta_data' in definition) = 0 THEN
                IF position('user_role_val := UPPER(COALESCE(NEW.raw_user_meta_data->>''role'', ''STUDENT''));' in definition) = 0 THEN
                    RAISE EXCEPTION 'Unexpected auth trigger definition; review role assignment before applying this migration';
                END IF;
                definition := replace(definition,
                    'user_role_val := UPPER(COALESCE(NEW.raw_user_meta_data->>''role'', ''STUDENT''));',
                    'user_role_val := CASE
                        WHEN UPPER(COALESCE(NEW.raw_app_meta_data->>''role'', '''')) = ''ADMIN'' THEN ''ADMIN''
                        WHEN UPPER(COALESCE(NEW.raw_user_meta_data->>''role'', '''')) = ''TEACHER'' THEN ''TEACHER''
                        ELSE ''STUDENT'' END;');
                -- Existing application roles remain authoritative on profile updates.
                definition := replace(definition,
                    'IF user_role_val = ''STUDENT'' THEN',
                    'SELECT u.role::text INTO user_role_val FROM public.users u WHERE u.id=NEW.id;
                     IF user_role_val = ''STUDENT'' THEN');
                EXECUTE definition;
            END IF;
            ALTER FUNCTION public.handle_new_auth_user() SET search_path = '';
        END
        $roles$;
    """)


def downgrade() -> None:
    raise RuntimeError(
        "A reviewed migration is required; self-assigned administrator roles must not be restored."
    )
