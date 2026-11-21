"""User-requested bulk confirmation of source-matched targets, with preserved history."""

from __future__ import annotations

import datetime
import uuid

from sqlalchemy import delete, insert, select

from app.core.exceptions import AppException
from app.modules.admin import diagnostic_review as review_module
from app.modules.admin.diagnostic_review import load_review_batch, review_proposal
from app.modules.admin.diagnostic_staging import _digest, protected_snapshot
from app.modules.admin.diagnostic_tagging import value
from app.modules.admin.diagnostic_taxonomy import VERSION_ID, DiagnosticTagContext
from app.modules.admin.enums import SkillTagRole
from app.modules.admin.models import AuditEvent, QuestionVersion, TaxonomyVersion
from app.modules.admin.service import AuditService
from app.modules.admin.tagging_service import TaggingValidationEngine
from app.modules.assessments.models import Question, QuestionSkillTag
from app.modules.users.models import User, UserRole


def normalized_tags(tags):
    result = []
    for tag in tags:
        context = dict(value(tag, "context") or {})
        context.pop("basis", None)
        context.pop("confirmation_method", None)
        role = value(tag, "role", "primary")
        result.append(
            (
                str(value(tag, "skill_id")),
                getattr(role, "value", str(role)),
                float(value(tag, "weight", 1)),
                context,
            )
        )
    return sorted(result, key=lambda row: row[0])


async def confirmation_snapshot(db, version_ids, question_ids):
    protected = await protected_snapshot(db, version_ids)
    protected.pop("questions", None)
    protected.pop("question_skill_tags", None)
    protected["question_content"] = await _digest(
        db, Question.__table__, exclude_columns={"version", "updated_at", "updated_by_user_id"}
    )
    protected["other_question_tags"] = await _digest(
        db, QuestionSkillTag.__table__, QuestionSkillTag.question_id.not_in(question_ids)
    )
    return protected


async def confirm_proposed_targets(db, actor_id: uuid.UUID, *, apply=False, progress=None):
    actor = await db.get(User, actor_id)
    if not actor or not actor.is_active or actor.role != UserRole.ADMIN:
        raise AppException("Bulk confirmation requires an active administrator", "FORBIDDEN", 403)
    known = review_module.source_fingerprints()["questions"]
    rows = (
        await db.execute(
            select(Question.id, Question.external_id)
            .where(Question.external_id.in_(list(known)))
            .order_by(Question.id)
        )
    ).all()
    ids = [row[0] for row in rows]
    batch = await load_review_batch(db, ids, lock=apply)
    if not batch.release:
        raise AppException(
            "The diagnostic draft must be staged first", "DIAGNOSTIC_RELEASE_UNAVAILABLE", 409
        )
    version_ids = list((await db.scalars(select(TaxonomyVersion.id))).all())
    before = await confirmation_snapshot(db, version_ids, ids)
    plans = []
    blocked = []
    already = []
    validated = set()
    for index, (qid, external) in enumerate(rows):
        question = batch.questions[qid]
        proposal = await review_proposal(db, qid, batch=batch)
        desired = [
            {
                "skill_id": tag.skill_id,
                "role": tag.role,
                "weight": tag.weight,
                "context": {
                    **tag.context.model_dump(mode="json"),
                    "basis": "REVIEWED",
                    "confirmation_method": "USER_BULK",
                },
            }
            for tag in proposal.tags
        ]
        same = normalized_tags(question.skill_tags) == normalized_tags(desired)
        if same and all(
            (tag.context or {}).get("basis") == "REVIEWED" for tag in question.skill_tags
        ):
            already.append(str(qid))
            continue
        if same:
            proposal = await review_proposal(db, qid, batch=batch, allow_existing_targets=True)
        if not proposal.applicable:
            blocked.append(
                {"question_id": str(qid), "external_id": external, "reasons": proposal.reasons}
            )
            continue
        for tag in desired:
            DiagnosticTagContext.model_validate(tag["context"])
        signature = (
            question.task_type_id,
            tuple((str(t["skill_id"]), t["role"], t["weight"]) for t in desired),
        )
        if signature not in validated:
            await TaggingValidationEngine.validate_skill_tags(db, desired, question.task_type_id)
            validated.add(signature)
        plans.append((question, proposal, desired))
        if progress and (index + 1) % 50 == 0:
            progress({"phase": "preflight", "checked": index + 1, "total": len(rows)})
    report = {
        "mode": "apply" if apply else "dry-run",
        "batch_id": str(uuid.uuid4()),
        "taxonomy_version_id": VERSION_ID,
        "confirmation_method": "USER_REQUESTED_BULK",
        "independent_item_review": False,
        "questions_found": len(rows),
        "missing": sorted(set(known) - {row[1] for row in rows}),
        "questions_to_confirm": len(plans),
        "targets_to_confirm": sum(len(tags) for _, _, tags in plans),
        "already_confirmed": len(already),
        "protected_manual_edits": blocked,
        "committed": False,
        "before": before,
        "items": [
            {
                "question_id": str(q.id),
                "external_id": q.external_id,
                "previous_version": q.version,
                "targets": len(tags),
                "source_flags": proposal.flags,
            }
            for q, proposal, tags in plans
        ],
    }
    if report["missing"]:
        raise AppException(
            "Some prepared questions are missing; no bulk changes were applied",
            "PROPOSAL_CONTEXT_MISSING",
            409,
        )
    if apply and plans:
        frozen = {
            (row[0], row[1])
            for row in (
                await db.execute(
                    select(QuestionVersion.question_id, QuestionVersion.version).where(
                        QuestionVersion.question_id.in_(ids)
                    )
                )
            ).all()
        }
        now = datetime.datetime.now(datetime.UTC)
        tag_rows = []
        audit_rows = []
        for question, proposal, tags in plans:
            old_version = question.version
            if (question.id, question.version) in frozen:
                question.version += 1
            question.updated_by_user_id = actor_id
            question.updated_at = now
            for tag in tags:
                tag_rows.append(
                    {
                        "id": uuid.uuid4(),
                        "question_id": question.id,
                        "skill_id": tag["skill_id"],
                        "role": SkillTagRole(tag["role"]),
                        "weight": tag["weight"],
                        "context": tag["context"],
                        "created_at": now,
                        "updated_at": now,
                    }
                )
            audit_rows.append(
                {
                    "id": uuid.uuid4(),
                    "actor_user_id": actor_id,
                    "action": "confirm_taxonomy_targets",
                    "entity_type": "question",
                    "entity_id": question.id,
                    "created_at": now,
                    "payload": {
                        "batch_id": report["batch_id"],
                        "method": "user_requested_bulk_confirmation",
                        "independent_item_review": False,
                        "taxonomy_version_id": VERSION_ID,
                        "source_record_sha256": proposal.source_record_sha256,
                        "previous_version": old_version,
                        "version": question.version,
                        "targets": [
                            {"skill_code": tag.skill_code, "weight": tag.weight, "role": tag.role}
                            for tag in proposal.tags
                        ],
                        "source_content_flags": proposal.flags,
                    },
                }
            )
        applied_ids = [q.id for q, _, _ in plans]
        await db.execute(
            delete(QuestionSkillTag.__table__).where(QuestionSkillTag.question_id.in_(applied_ids))
        )
        await db.execute(insert(QuestionSkillTag.__table__), tag_rows)
        await db.execute(insert(AuditEvent.__table__), audit_rows)
        await db.flush()
        for question, _, _ in plans:
            db.expire(question, ["skill_tags"])
        await AuditService.log_event(
            db,
            actor_id,
            "auto_confirm_proposed_targets",
            "taxonomy_version",
            uuid.UUID(VERSION_ID),
            {
                "batch_id": report["batch_id"],
                "questions": len(plans),
                "targets": len(tag_rows),
                "method": "user_requested_bulk_confirmation",
                "independent_item_review": False,
                "taxonomy_activation": False,
                "publication": False,
            },
        )
    after = await confirmation_snapshot(db, version_ids, ids)
    report["after"] = after
    report["protected_records_unchanged"] = before == after
    if not report["protected_records_unchanged"]:
        await db.rollback()
        raise AppException(
            "A protected bank or result record changed; the batch was rolled back",
            "CONFIRMATION_INVARIANT_FAILED",
            409,
        )
    if apply and plans:
        stored = (
            await db.execute(
                select(
                    QuestionSkillTag.question_id,
                    QuestionSkillTag.skill_id,
                    QuestionSkillTag.role,
                    QuestionSkillTag.weight,
                    QuestionSkillTag.context,
                ).where(QuestionSkillTag.question_id.in_([q.id for q, _, _ in plans]))
            )
        ).all()
        by_question = {}
        for row in stored:
            by_question.setdefault(row.question_id, []).append(dict(row._mapping))
        if any(
            normalized_tags(by_question.get(q.id, [])) != normalized_tags(tags)
            or not all(
                t["context"]["basis"] == "REVIEWED"
                and t["context"]["confirmation_method"] == "USER_BULK"
                for t in by_question.get(q.id, [])
            )
            for q, _, tags in plans
        ):
            await db.rollback()
            raise AppException(
                "The written targets did not match the confirmed proposal",
                "CONFIRMATION_INVARIANT_FAILED",
                409,
            )
        await db.commit()
        report["committed"] = True
    report["verified"] = True
    return report
