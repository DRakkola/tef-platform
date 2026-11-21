"""Published bank revisions used for authoring review, delivery, and scoring."""

from types import SimpleNamespace

from sqlalchemy import select

from app.modules.admin.models import QuestionVersion
from app.modules.assessments.diagnostic_report import frozen_result_question
from app.modules.assessments.models import AssessmentSection, AssessmentSectionQuestion
from app.modules.assessments.schemas import QuestionStudentResponse


async def section_views(db, assessment, *, student=False):
    rows = (await db.execute(select(AssessmentSectionQuestion, QuestionVersion).join(
        AssessmentSection, AssessmentSection.id == AssessmentSectionQuestion.assessment_section_id
    ).outerjoin(QuestionVersion, QuestionVersion.id == AssessmentSectionQuestion.question_version_id).where(
        AssessmentSection.assessment_id == assessment.id
    ))).all()
    pinned = {(a.assessment_section_id, a.question_id): (a, v) for a, v in rows}
    sections = []
    for section in assessment.sections:
        questions = []
        for question in section.questions:
            association, version = pinned.get((section.id, question.id), (None, None))
            view = frozen_result_question(question, SimpleNamespace(question_version=version), {}) if version else question
            if student:
                values = {field: getattr(view, field, None) for field in (
                    "id", "prompt", "instructions", "question_type", "level", "difficulty", "points", "media_url", "target_cefr", "difficulty_rating", "cognitive_complexity",
                )}
                values["response_type"] = getattr(view, "response_type", None) or "single_choice"
                values["section_id"] = section.id
                values["order_index"] = association.order_index if association else question.order_index
                values["options"] = [{"id": o.id, "content": o.content, "order_index": o.order_index} for o in view.options]
                values["skill_tags"] = []
                stimulus = getattr(view, "stimulus", None)
                if isinstance(stimulus, SimpleNamespace):
                    from app.modules.admin.bank_service import student_stimulus

                    stimulus = student_stimulus(vars(stimulus))
                values["stimulus"] = stimulus
                view = QuestionStudentResponse.model_validate(values)
            questions.append(view)
        sections.append(SimpleNamespace(
            id=section.id, assessment_id=assessment.id, title=section.title, instructions=section.instructions,
            order_index=section.order_index, duration_seconds=section.duration_seconds,
            passage_text=section.passage_text, media_url=section.media_url, questions=questions,
        ))
    return sections


async def freeze_sections(db, assessment, actor_id=None):
    """Pin inline legacy questions too, without publishing them into the bank."""
    from app.modules.assessments.question_serializer import QuestionSerializer

    questions = {q.id: q for section in assessment.sections for q in section.questions}
    associations = list((await db.scalars(select(AssessmentSectionQuestion).join(AssessmentSection).where(
        AssessmentSection.assessment_id == assessment.id
    ))).all())
    for association in associations:
        if association.question_version_id:
            continue
        question = questions[association.question_id]
        version = await db.scalar(select(QuestionVersion).where(QuestionVersion.question_id == question.id, QuestionVersion.version == question.version))
        if version is None:
            snapshot = QuestionSerializer.to_frozen_snapshot(question)
            version = QuestionVersion(
                question_id=question.id, version=question.version, prompt=question.prompt,
                explanation=question.explanation, question_type=getattr(question.question_type, "value", question.question_type),
                difficulty=question.difficulty, level=question.level, points=question.points,
                options_snapshot=snapshot["options"], snapshot_payload=snapshot, created_by_user_id=actor_id,
            )
            db.add(version)
            await db.flush()
        association.question_version_id = version.id
        question.is_live_delivered = True
    await db.flush()
