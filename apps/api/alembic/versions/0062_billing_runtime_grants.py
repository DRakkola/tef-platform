"""Grant the restricted local API role access to billing allowance ledgers."""

from alembic import op

revision = "0062_billing_runtime_grants"
down_revision = "0061_referral_writing_scopes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        DO $billing_grant$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM pg_roles
                WHERE rolname = 'tef_local_app'
                  AND rolbypassrls
                  AND has_table_privilege(oid, 'public.learning_usage', 'SELECT')
                  AND has_table_privilege(oid, 'public.learning_usage', 'INSERT')
            ) THEN
                GRANT SELECT, INSERT ON public.learning_pack_allocations,
                    public.learning_referral_redemptions TO tef_local_app;
            END IF;
        END
        $billing_grant$;
    """)


def downgrade() -> None:
    op.execute("""
        DO $billing_revoke$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'tef_local_app') THEN
                REVOKE SELECT, INSERT ON public.learning_pack_allocations,
                    public.learning_referral_redemptions FROM tef_local_app;
            END IF;
        END
        $billing_revoke$;
    """)
