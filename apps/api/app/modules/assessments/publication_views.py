"""Published bank revisions used for authoring review, delivery, and scoring."""

import uuid
from types import SimpleNamespace

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.exceptions import AppException
from app.modules.admin.models import AssessmentVersion, QuestionVersion
from app.modules.assessments.diagnostic_report import frozen_result_question
from app.modules.assessments.models import AssessmentSection, AssessmentSectionQuestion, Question
from app.modules.assessments.published_metadata import (
    validate_published_question_metadata,
)
from app.modules.assessments.schemas import QuestionStudentResponse


async def fixed_pins(db, attempt):
    if attempt.form_snapshot:
        return {
            uuid.UUID(i["id"]): uuid.UUID(i["revision"]) for i in attempt.form_snapshot["items"]
        }
    if not attempt.assessment_version_id:
        return {}
    version = await db.get(AssessmentVersion, attempt.assessment_version_id)
    if not version or version.assessment_id != attempt.assessment_id:
        raise AppException("Incorrect assessment revision.", "ASSESSMENT_VERSION_MISMATCH", 409)
    return {
        uuid.UUID(q["id"]): uuid.UUID(q["question_version_id"])
        for section in version.sections_snapshot or []
        for q in section["questions"]
        if q.get("question_version_id")
    }


async def fixed_grade_view(db, assessment, attempt):
    return SimpleNamespace(
        id=assessment.id,
        title=assessment.title,
        assessment_type=assessment.assessment_type,
        is_diagnostic=False,
        scoring_policy=assessment.scoring_policy,
        pass_percentage=assessment.pass_percentage,
        sections=await section_views(db, assessment, attempt=attempt),
    )


async def form_rows(db, assessment, attempt):
    from .bank_models import QuestionGroupVersion

    pins = await fixed_pins(db, attempt)
    versions = {
        v.id: v
        for v in await db.scalars(
            select(QuestionVersion).where(QuestionVersion.id.in_(pins.values()))
        )
    }
    items = attempt.form_snapshot["items"]
    group_ids = {uuid.UUID(i["group_version"]) for i in items if i["group_version"]}
    bundles = {
        g.id: g.snapshot_payload
        for g in await db.scalars(
            select(QuestionGroupVersion).where(QuestionGroupVersion.id.in_(group_ids))
        )
    }
    rows = []
    sections = {}
    contexts = {}
    for index, item in enumerate(items):
        qid = uuid.UUID(item["id"])
        version = versions.get(pins[qid])
        if not version or version.question_id != qid or not version.snapshot_payload:
            raise AppException("Révision indisponible.", "QUESTION_VERSION_MISMATCH", 409)
        section = item["category"][:2]
        if section not in sections:
            sections[section] = SimpleNamespace(
                id=uuid.uuid5(attempt.id, section),
                order_index=len(sections),
                title="Compréhension écrite" if section == "CE" else "Compréhension orale",
                instructions=None,
                duration_seconds=None,
                passage_text=None,
                media_url=None,
                questions=[],
            )
        group = item["group_version"]
        if group:
            if uuid.UUID(group) not in bundles:
                raise AppException("Groupe indisponible.", "QUESTION_VERSION_MISMATCH", 409)
            contexts[str(qid)] = bundles[uuid.UUID(group)]
        s = sections[section]
        s.questions.append(SimpleNamespace(id=qid, version=version.version))
        rows.append(
            (
                SimpleNamespace(
                    assessment_section_id=s.id,
                    question_id=qid,
                    question_version_id=version.id,
                    order_index=index,
                ),
                version,
            )
        )
    return rows, list(sections.values()), contexts


async def section_views(db, assessment, *, student=False, attempt=None, publishing=False):
    if attempt is None or attempt.form_snapshot is None:
        return await _fixed_sections(db, assessment, student, attempt, publishing)
    rows, source_sections, contexts = await form_rows(db, assessment, attempt)
    return await _render_sections(
        db, assessment, student, attempt, publishing, rows, source_sections, contexts
    )


async def _fixed_sections(db, assessment, student, attempt, publishing):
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
    for link, revision in rows:
        if link.question_version_id and (not revision or revision.question_id != link.question_id):
            raise AppException(
                "Question revision does not match the assignment.", "QUESTION_VERSION_MISMATCH", 409
            )
    return await _render_sections(
        db, assessment, student, attempt, publishing, rows, assessment.sections, None
    )


async def _render_sections(
    db, assessment, student, attempt, publishing, rows, source_sections, contexts
):
    pinned = {(a.assessment_section_id, a.question_id): (a, v) for a, v in rows}
    if attempt:
        pins = await fixed_pins(db, attempt)
        if pins and pins != {a.question_id: a.question_version_id for a, _ in rows}:
            raise AppException(
                "Assessment question pins changed.", "QUESTION_VERSION_MISMATCH", 409
            )
    sections = []
    from app.modules.assessments.candidate_context import group_contexts, question_context

    identities = []
    for section in source_sections:
        for question in section.questions:
            _, version = pinned.get((section.id, question.id), (None, None))
            identities.append(
                SimpleNamespace(
                    id=question.id, version=version.version if version else question.version
                )
            )
    if contexts is None:
        contexts = await group_contexts(db, identities) if student else {}
    groups = await group_contexts(db, identities, selection_only=True) if publishing else {}
    for section in sorted(source_sections, key=lambda section: section.order_index):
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
                view.question_version_id = association.question_version_id
                view.question_group_version_id = groups.get(str(question.id), {}).get("_version_id")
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
                    and not (attempt and attempt.form_snapshot)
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
    from app.modules.admin.question_versioning import publication_snapshot, write_snapshot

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
            try:
                data = await publication_snapshot(db, question, actor_id, inline=True)
            except AppException as exc:
                if exc.code != "PUBLISHED_METADATA_INVALID" or not isinstance(exc.details, dict):
                    raise
                raise AppException(
                    "Invalid inline question metadata",
                    exc.code,
                    422,
                    details={
                        "issues": [
                            f"questions.{question.id}.{issue}" for issue in exc.details["issues"]
                        ]
                    },
                ) from exc
            version = write_snapshot(db, question, None, actor_id, data=data)
            await db.flush()
        association.question_version_id = version.id
        question.is_live_delivered = True
    await db.flush()
    for association in associations:
        revision = await db.get(QuestionVersion, association.question_version_id)
        if not revision or revision.question_id != association.question_id:
            raise AppException(
                "Question revision does not match the assignment.", "QUESTION_VERSION_MISMATCH", 409
            )
        data = revision.snapshot_payload or {}
        if data.get("snapshot_schema_version", 1) != 1:
            validate_published_question_metadata(data)
            if (
                data["question_id"] != str(revision.question_id)
                or data["version"] != revision.version
            ):
                raise AppException("Snapshot identity mismatch.", "QUESTION_VERSION_MISMATCH", 409)
            if assessment.assessment_type.value not in ("mixed", data["modality"]):
                raise AppException(
                    "Question modality does not match assessment.",
                    "PUBLISHED_METADATA_INVALID",
                    422,
                    details={
                        "issues": [
                            f"questions.{revision.question_id}.tef_section: incompatible modality"
                        ]
                    },
                )
