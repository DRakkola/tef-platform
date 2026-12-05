"""Explicitly requested question validation and publication through lifecycle gates."""

import uuid

from sqlalchemy import select

from app.core.exceptions import AppException
from app.modules.admin.diagnostic_proposals import fingerprint
from app.modules.admin.diagnostic_staging import _digest
from app.modules.admin.models import QuestionVersion
from app.modules.admin.question_lifecycle_service import QuestionLifecycleService
from app.modules.admin.question_versioning import current_snapshot, revision_is_pinned
from app.modules.admin.service import AuditService
from app.modules.assessments.models import Question, Stimulus
from app.modules.assessments.question_validation import QuestionValidationEngine
from app.modules.users.models import User, UserRole

PUBLICATION_NOTE = "User-requested bulk publication after automated validation; not an independent pedagogical review."
LIFECYCLE_FIELDS = {"status", "version", "updated_at", "updated_by_user_id", "is_live_delivered"}


def content_fingerprint(question):
    fields = {}
    for column in Question.__table__.c:
        if column.name in LIFECYCLE_FIELDS | {"created_at"}:
            continue
        value = getattr(question, column.name)
        fields[column.name] = (
            str(value) if isinstance(value, uuid.UUID) else getattr(value, "value", value)
        )
    fields["options"] = [
        {
            "id": str(o.id),
            "content": o.content,
            "is_correct": o.is_correct,
            "order_index": o.order_index,
            "explanation": o.explanation,
            "distractor_rationale": o.distractor_rationale,
        }
        for o in sorted(question.options, key=lambda o: o.order_index)
    ]
    fields["tags"] = [
        {
            "skill_id": str(t.skill_id),
            "role": getattr(t.role, "value", t.role),
            "weight": t.weight,
            "context": t.context,
        }
        for t in sorted(question.skill_tags, key=lambda t: str(t.skill_id))
    ]
    return fingerprint(fields)


async def validate_and_publish(db, question_id, actor_id):
    actor = await db.get(User, actor_id)
    if not actor or not actor.is_active or actor.role != UserRole.ADMIN:
        raise AppException("Publication requires an active administrator", "FORBIDDEN", 403)
    await db.execute(select(Question.id).where(Question.id == question_id).with_for_update())
    q = await QuestionLifecycleService.get_question_with_relations(db, question_id)
    if q.stimulus_id:
        await db.execute(
            select(Stimulus)
            .where(Stimulus.id == q.stimulus_id)
            .with_for_update(read=True)
            .execution_options(populate_existing=True)
        )
    before = content_fingerprint(q)
    frozen = (
        await db.execute(
            select(QuestionVersion.id, QuestionVersion.version).where(
                QuestionVersion.question_id == q.id
            )
        )
    ).all()
    working = await current_snapshot(db, q)
    pinned = await revision_is_pinned(db, q, working)
    old_ids = [v.id for v in frozen if v.version != q.version or pinned]
    old_versions = await _digest(db, QuestionVersion.__table__, QuestionVersion.id.in_(old_ids))
    result = await QuestionValidationEngine.validate_and_persist(
        db, q, actor_id, check_duplication=True
    )
    report = {
        "id": str(q.id),
        "external_id": q.external_id,
        "previous_status": q.status,
        "version": q.version,
        "errors": [e.model_dump(mode="json") for e in result.errors],
        "warnings": [e.model_dump(mode="json") for e in result.warnings],
    }
    if result.errors:
        report["outcome"] = "blocked"
        await AuditService.log_event(
            db,
            actor_id,
            "bulk_publication_blocked",
            "question",
            q.id,
            {"errors": report["errors"], "method": "user_requested_automatic_validation"},
        )
    elif q.status == "published":
        report["outcome"] = "already_published"
    elif q.status == "archived":
        report["outcome"] = "archived_preserved"
    else:
        # Imported groups may already pin the working revision. Never rewrite it.
        if working and pinned:
            previous = q.version
            q.version = max([v.version for v in frozen] + [q.version]) + 1
            await db.flush()
            await AuditService.log_event(
                db,
                actor_id,
                "advance_publication_revision",
                "question",
                q.id,
                {"from_version": previous, "to_version": q.version},
            )
        if q.status in {"draft", "rejected"}:
            await QuestionLifecycleService.submit_for_review(
                db, q.id, actor_id, comments=PUBLICATION_NOTE
            )
        if q.status == "in_review":
            await QuestionLifecycleService.approve_question(
                db, q.id, actor_id, notes=PUBLICATION_NOTE
            )
        if q.status != "approved":
            raise AppException(
                "Unexpected question lifecycle state", "LIFECYCLE_STATE_CONFLICT", 409
            )
        await QuestionLifecycleService.publish_question(
            db, q.id, actor_id, changelog=PUBLICATION_NOTE
        )
        report.update(outcome="published", version=q.version)
    if before != content_fingerprint(q) or old_versions != await _digest(
        db, QuestionVersion.__table__, QuestionVersion.id.in_(old_ids)
    ):
        await db.rollback()
        raise AppException(
            "Publication changed protected content or a frozen revision",
            "PUBLICATION_INVARIANT_FAILED",
            409,
        )
    await db.commit()
    return report
