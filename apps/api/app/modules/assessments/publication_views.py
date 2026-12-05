"""Published bank revisions used for authoring review, delivery, and scoring."""

from types import SimpleNamespace

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.modules.admin.models import QuestionVersion
from app.modules.assessments.diagnostic_report import frozen_result_question
from app.modules.assessments.models import AssessmentSection, AssessmentSectionQuestion, Question
from app.modules.assessments.schemas import QuestionStudentResponse


async def section_views(db, assessment, *, student=False):
    rows = (
        await db.execute(
            select(AssessmentSectionQuestion, QuestionVersion)
            .join(
                AssessmentSection,
                AssessmentSection.id == AssessmentSectionQuestion.assessment_section_id,
            )
            .outerjoin(
                QuestionVersion, QuestionVersion.id == AssessmentSectionQuestion.question_version_id
            )
            .where(AssessmentSection.assessment_id == assessment.id)
        )
    ).all()
    pinned = {(a.assessment_section_id, a.question_id): (a, v) for a, v in rows}
    sections = []
    from app.modules.assessments.candidate_context import group_contexts, question_context

    identities = []
    for section in assessment.sections:
        for question in section.questions:
            _, version = pinned.get((section.id, question.id), (None, None))
            identities.append(
                SimpleNamespace(
                    id=question.id, version=version.version if version else question.version
                )
            )
    contexts = await group_contexts(db, identities) if student else {}
    for section in sorted(assessment.sections, key=lambda section: section.order_index):
        questions = []
        for question in section.questions:
            association, version = pinned.get((section.id, question.id), (None, None))
            view = (
                frozen_result_question(question, SimpleNamespace(question_version=version), {})
                if version
                else question
            )
            if association is not None and isinstance(view, SimpleNamespace):
                view.order_index = association.order_index
            if student:
                values = {
                    field: getattr(view, field, None)
                    for field in (
                        "id",
                        "prompt",
                        "instructions",
                        "question_type",
                        "level",
                        "difficulty",
                        "points",
                        "media_url",
                        "target_cefr",
                        "difficulty_rating",
                        "cognitive_complexity",
                    )
                }
                values["response_type"] = getattr(view, "response_type", None) or "single_choice"
                values["section_id"] = section.id
                values["order_index"] = (
                    association.order_index if association else question.order_index
                )
                values["options"] = [
                    {"id": o.id, "content": o.content, "order_index": o.order_index}
                    for o in view.options
                ]
                values["skill_tags"] = []
                stimulus = getattr(view, "stimulus", None)
                if isinstance(stimulus, SimpleNamespace):
                    from app.modules.admin.bank_service import student_stimulus

                    stimulus = student_stimulus(vars(stimulus))
                values["stimulus"] = stimulus
                public = QuestionStudentResponse.model_validate(values)
                # Match the pinned revision rather than an author's current draft.
                context = contexts.get(str(question.id))
                if (
                    version
                    and context
                    and not any(
                        member["id"] == str(question.id) and member["version"] == version.version
                        for member in context.get("questions", [])
                    )
                ):
                    context = None
                from app.modules.admin.bank_service import stimulus_snapshot

                snapshot = (
                    version.snapshot_payload
                    if version
                    else {
                        "stimulus": stimulus_snapshot(question.stimulus)
                        if question.stimulus
                        else None,
                        "bank_payload": question.bank_payload,
                        "scoring_payload": question.scoring_payload,
                    }
                )
                view = question_context(public, context, snapshot)
            questions.append(view)
        sections.append(
            SimpleNamespace(
                id=section.id,
                assessment_id=assessment.id,
                title=section.title,
                instructions=section.instructions,
                order_index=section.order_index,
                duration_seconds=section.duration_seconds,
                passage_text=section.passage_text,
                media_url=section.media_url,
                questions=sorted(questions, key=lambda question: question.order_index),
            )
        )
    return sections


async def freeze_sections(db, assessment, actor_id=None):
    """Pin inline legacy questions too, without publishing them into the bank."""
    from app.modules.assessments.question_serializer import QuestionSerializer

    questions = {q.id: q for section in assessment.sections for q in section.questions}
    associations = list(
        (
            await db.scalars(
                select(AssessmentSectionQuestion)
                .join(AssessmentSection)
                .where(AssessmentSection.assessment_id == assessment.id)
            )
        ).all()
    )
    pending = [a for a in associations if a.question_version_id is None]
    if pending:
        locked = await db.scalars(
            select(Question)
            .where(Question.id.in_([a.question_id for a in pending]))
            .order_by(Question.id)
            .with_for_update()
            .options(
                selectinload(Question.options),
                selectinload(Question.skill_tags),
                selectinload(Question.stimulus),
                selectinload(Question.provenance),
            )
            .execution_options(populate_existing=True)
        )
        questions.update((question.id, question) for question in locked)
    for association in pending:
        question = questions[association.question_id]
        version = await db.scalar(
            select(QuestionVersion).where(
                QuestionVersion.question_id == question.id,
                QuestionVersion.version == question.version,
            )
        )
        if version is None:
            snapshot = QuestionSerializer.to_frozen_snapshot(question)
            version = QuestionVersion(
                question_id=question.id,
                version=question.version,
                prompt=question.prompt,
                explanation=question.explanation,
                question_type=getattr(question.question_type, "value", question.question_type),
                difficulty=question.difficulty,
                level=question.level,
                points=question.points,
                options_snapshot=snapshot["options"],
                snapshot_payload=snapshot,
                created_by_user_id=actor_id,
            )
            db.add(version)
            await db.flush()
        association.question_version_id = version.id
        question.is_live_delivered = True
    await db.flush()
