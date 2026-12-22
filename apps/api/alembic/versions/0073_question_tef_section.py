"""Classify existing question-bank items into the five CE and four CO sections."""

import sqlalchemy as sa

from alembic import op

revision = "0073_question_tef_section"
down_revision = "0072_diagnostic_format"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("questions") as batch:
        batch.add_column(sa.Column("tef_section", sa.String(3), nullable=True))
        batch.create_check_constraint(
            "ck_questions_tef_section",
            "tef_section IN ('CE1','CE2','CE3','CE4','CE5','CO1','CO2','CO3','CO4')",
        )
    questions = sa.table(
        "questions",
        sa.column("tef_section"),
        sa.column("task_type_id"),
        sa.column("bank_payload", sa.JSON),
    )
    tasks = sa.table("task_types", sa.column("id"), sa.column("code"))
    task_section = sa.case(
        {
            "daily_document": "CE1",
            "sentence_gap": "CE2",
            "text_gap": "CE2",
            "document_matching": "CE3",
            "graph_matching": "CE3",
            "administrative_document": "CE4",
            "professional_document": "CE4",
            "press_article": "CE5",
            "short_announcement": "CO2",
            "public_survey": "CO2",
            "radio_broadcast": "CO3",
            "conversation_extract": "CO4",
            "message_association": "CO4",
            "phonological_recognition": "CO4",
        },
        value=tasks.c.code,
    )
    payload = questions.c.bank_payload
    section = sa.case(
        (
            payload["source_metadata"]["section_title"].as_string()
            == "Documents oraux analytiques",
            "CO4",
        ),
        (payload["format_code"].as_string() == "CO_AUDIO_IMAGE_MC4", "CO1"),
        else_=sa.select(task_section)
        .where(tasks.c.id == questions.c.task_type_id)
        .scalar_subquery(),
    )
    op.execute(questions.update().values(tef_section=section))
    op.create_index("ix_questions_tef_section", "questions", ["tef_section"])


def downgrade() -> None:
    op.drop_index("ix_questions_tef_section", table_name="questions")
    with op.batch_alter_table("questions") as batch:
        batch.drop_constraint("ck_questions_tef_section", type_="check")
        batch.drop_column("tef_section")
