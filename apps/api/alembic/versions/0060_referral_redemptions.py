"""Add two-sided referral rewards and a ledger of redeemed learning allowances."""

import sqlalchemy as sa

from alembic import op

revision = "0060_referral_redemptions"
down_revision = "0059_learning_urgency_pack"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "learning_referral_redemptions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("feature", sa.String(40), nullable=False),
        sa.Column("units", sa.Integer(), nullable=False),
        sa.Column("credits", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "user_id", "request_id", name="uq_learning_referral_redemption_request"
        ),
        sa.CheckConstraint(
            "credits > 0 AND units > 0", name="ck_learning_referral_redemption_positive"
        ),
    )
    op.execute("ALTER TABLE learning_referral_redemptions ENABLE ROW LEVEL SECURITY")
    op.execute("REVOKE ALL ON TABLE learning_referral_redemptions FROM PUBLIC")
    op.add_column("learning_usage", sa.Column("referral_redemption_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_learning_usage_referral_redemption",
        "learning_usage",
        "learning_referral_redemptions",
        ["referral_redemption_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_learning_usage_referral_redemption_id", "learning_usage", ["referral_redemption_id"]
    )
    op.add_column(
        "learning_referrals", sa.Column("invitee_reward_grant_id", sa.Uuid(), nullable=True)
    )
    op.create_foreign_key(
        "fk_learning_referrals_invitee_reward_grant",
        "learning_referrals",
        "credit_grants",
        ["invitee_reward_grant_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_unique_constraint(
        "uq_learning_referrals_invitee_reward_grant",
        "learning_referrals",
        ["invitee_reward_grant_id"],
    )
    op.execute("""
        UPDATE credit_grants
        SET allowed_features = '["referral_redemption"]'
        WHERE id IN (SELECT reward_grant_id FROM learning_referrals WHERE reward_grant_id IS NOT NULL)
    """)


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM learning_referral_redemptions)
               OR EXISTS (SELECT 1 FROM learning_referrals WHERE invitee_reward_grant_id IS NOT NULL) THEN
                RAISE EXCEPTION 'Cannot remove active two-sided rewards or redemption records';
            END IF;
        END $$;
    """)
    op.execute("""
        UPDATE credit_grants
        SET allowed_features = '["ai_writing", "ai_speaking"]'
        WHERE id IN (SELECT reward_grant_id FROM learning_referrals WHERE reward_grant_id IS NOT NULL)
    """)
    op.drop_constraint(
        "uq_learning_referrals_invitee_reward_grant", "learning_referrals", type_="unique"
    )
    op.drop_constraint(
        "fk_learning_referrals_invitee_reward_grant", "learning_referrals", type_="foreignkey"
    )
    op.drop_column("learning_referrals", "invitee_reward_grant_id")
    op.drop_index("ix_learning_usage_referral_redemption_id", table_name="learning_usage")
    op.drop_constraint(
        "fk_learning_usage_referral_redemption", "learning_usage", type_="foreignkey"
    )
    op.drop_column("learning_usage", "referral_redemption_id")
    op.drop_table("learning_referral_redemptions")
