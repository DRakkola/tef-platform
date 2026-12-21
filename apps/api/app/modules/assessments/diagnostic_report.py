"""Conservative, attempt-specific evidence for the preliminary reading report."""

import uuid
from types import SimpleNamespace

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.assessments.diagnostic_service import load_delivered_questions
from app.modules.assessments.enums import AttemptStatus
from app.modules.assessments.models import AttemptAnswer, Skill
from app.modules.assessments.schemas import (
    AdaptiveDiagnosticConfig,
    DiagnosticObservedSkillResponse,
    DiagnosticReportResponse,
)
from app.modules.assessments.skill_evidence import (
    delivered_snapshot,
    delivered_tags,
    document_cluster,
    tag_value,
)

DIAGNOSTIC_PRACTICE_THRESHOLD = 70.0


async def load_diagnostic_result_questions(
    db: AsyncSession, attempt_id: uuid.UUID, answers: dict[uuid.UUID, AttemptAnswer]
):
    questions = await load_delivered_questions(db, attempt_id)
    skill_ids = {
        uuid.UUID(str(tag_value(tag, "skill_id")))
        for question in questions
        for tag in delivered_tags(question, answers.get(question.id))
    }
    skills = {
        str(skill.id): skill
        for skill in await db.scalars(select(Skill).where(Skill.id.in_(skill_ids)))
    }
    return [
        frozen_result_question(question, answers.get(question.id), skills) for question in questions
    ]


def frozen_result_question(question, answer, skills):
    """Render corrections from the same published revision used for grading."""
    snapshot = delivered_snapshot(answer)
    if not snapshot:
        return question
    fields = {
        name: snapshot.get(name, getattr(question, name, None))
        for name in (
            "prompt",
            "instructions",
            "question_type",
            "order_index",
            "level",
            "difficulty",
            "points",
            "penalty_points",
            "explanation",
            "media_url",
            "response_type",
            "target_cefr",
            "difficulty_rating",
            "cognitive_complexity",
        )
    }
    return SimpleNamespace(
        **fields,
        id=question.id,
        section_id=None,
        stimulus=SimpleNamespace(**snapshot["stimulus"]) if snapshot.get("stimulus") else None,
        options=[
            SimpleNamespace(
                id=uuid.UUID(option["id"]),
                content=option["content"],
                order_index=option.get("order_index", index),
                is_correct=option.get("is_correct", False),
                explanation=option.get("explanation"),
            )
            for index, option in enumerate(snapshot.get("options", []))
        ],
        skill_tags=[
            SimpleNamespace(
                skill_id=uuid.UUID(tag["skill_id"]),
                skill=skills.get(str(tag["skill_id"])),
                subskill=tag.get("subskill"),
                context=tag.get("context") or {},
            )
            for tag in snapshot.get("skill_tags", [])
        ],
    )


def build_diagnostic_report(attempt, questions, answers) -> DiagnosticReportResponse:
    config = AdaptiveDiagnosticConfig.from_assessment(attempt.assessment.adaptive_config)
    complete = (
        attempt.status == AttemptStatus.SUBMITTED
        and attempt.score.estimated_level is not None
        and len(answers) >= config.min_items
    )
    level = attempt.score.estimated_level if complete else None
    labels = {
        "A2": "Zone A2 — les niveaux inférieurs ne sont pas distingués",
        "B1": "B1 estimé en compréhension écrite",
        "B2": "Zone B2 — les niveaux supérieurs ne sont pas distingués",
    }
    counts: dict[str, set] = {}
    documents: dict[str, set] = {}
    names = {}
    for question in questions:
        answer = answers.get(question.id)
        if answer is None:
            continue
        live_names = {str(t.skill_id): t.skill.name for t in question.skill_tags if t.skill}
        for tag in delivered_tags(question, answer):
            key = str(tag_value(tag, "skill_id"))
            counts.setdefault(key, set()).add(question.id)
            context = tag_value(tag, "context", {}) or {}
            if context.get("evidence_type", "DIRECT") == "DIRECT":
                documents.setdefault(key, set()).add(document_cluster(question, answer))
            names[key] = live_names.get(key, key)
    skills = []
    for key, ids in counts.items():
        data = (attempt.score.skill_scores or {}).get(key, {})
        percentage = float(data.get("percentage", 0)) if isinstance(data, dict) else float(data)
        independent = len(documents.get(key, set()))
        skills.append(
            DiagnosticObservedSkillResponse(
                skill_id=uuid.UUID(key),
                name=names[key],
                question_count=len(ids),
                independent_documents=independent,
                percentage=percentage,
                evidence_label="Signal préliminaire"
                if independent >= 2
                else "À confirmer par la pratique",
            )
        )
    combined = getattr(attempt, "diagnostic_format", None) == "ce_co"
    estimates = getattr(attempt.score, "modality_estimates", None) or {}
    if estimates and level is not None:
        labels[level] = f"{level} estimé en compréhension écrite"
    return DiagnosticReportResponse(
        scope="reading_listening" if combined else "reading",
        levels_by_modality={key: value["band"] for key, value in estimates.items()}
        if complete
        else {},
        unassessed_modalities=["writing", "speaking"]
        if combined
        else ["listening", "writing", "speaking"],
        complete=complete,
        answered_count=len(answers),
        minimum_answers=config.min_items * (2 if combined else 1),
        estimated_level_label=labels.get(level) if level else None,
        assessed_skills=skills,
    )
