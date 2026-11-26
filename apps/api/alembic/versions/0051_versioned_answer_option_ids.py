"""Keep selected option identities when mutable bank options are revised.

Revision ID: 0051_versioned_answer_option_ids
Revises: 0050_assessment_fork_lineage
"""

import sqlalchemy as sa

from alembic import context, op

revision = "0051_versioned_answer_option_ids"
down_revision = "0050_assessment_fork_lineage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if context.is_offline_mode():
        op.execute(
            "ALTER TABLE attempt_answers DROP CONSTRAINT IF EXISTS attempt_answers_selected_option_id_fkey"
        )
        op.execute(
            "ALTER TABLE attempt_answers DROP CONSTRAINT IF EXISTS fk_attempt_answers_selected_option_id_question_options"
        )
        return
    convention = {"fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s"}
    keys = sa.inspect(op.get_bind()).get_foreign_keys("attempt_answers")
    key = next(k for k in keys if k["constrained_columns"] == ["selected_option_id"])
    with op.batch_alter_table("attempt_answers", naming_convention=convention) as batch:
        batch.drop_constraint(
            key["name"] or "fk_attempt_answers_selected_option_id_question_options",
            type_="foreignkey",
        )


def downgrade() -> None:
    # Never erase historical answers to make an older mutable-option FK fit.
    orphans = (
        0
        if context.is_offline_mode()
        else (
            op.get_bind()
            .execute(
                sa.text(
                    "SELECT COUNT(*) FROM attempt_answers a LEFT JOIN question_options o ON o.id = a.selected_option_id WHERE a.selected_option_id IS NOT NULL AND o.id IS NULL"
                )
            )
            .scalar()
        )
    )
    if orphans:
        raise RuntimeError(
            "Cannot restore the option FK while historical answers reference archived option identities."
        )
    with op.batch_alter_table("attempt_answers") as batch:
        batch.create_foreign_key(
            "fk_attempt_answers_selected_option_id_question_options",
            "question_options",
            ["selected_option_id"],
            ["id"],
            ondelete="SET NULL",
        )
