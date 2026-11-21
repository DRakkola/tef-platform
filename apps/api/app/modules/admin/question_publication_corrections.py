"""Five explicitly approved editorial corrections, preserved as new revisions."""

import copy
import re
import uuid
from types import SimpleNamespace

from sqlalchemy import func, select

from app.core.exceptions import AppException
from app.modules.admin.bank_service import BankContentService
from app.modules.admin.diagnostic_taxonomy import VERSION_ID
from app.modules.admin.models import AuditEvent
from app.modules.admin.question_lifecycle_service import QuestionLifecycleService
from app.modules.admin.schemas import AdminStandaloneQuestionUpdate
from app.modules.admin.service import AdminContentService, AuditService
from app.modules.assessments.bank_schemas import StimulusPatch
from app.modules.assessments.models import Question, Skill
from app.modules.users.models import User, UserRole

CORRECTIONS = {
    "010": {
        "before": "Demain, je _____ au bureau à 8 heures.",
        "prefix": "Demain, j’",
        "suffix": " au bureau à 8 heures.",
        "options": ["vais", "irai", "irais", "aller"],
        "key": 1,
        "replacement": {"vais": "allais"},
        "reason": "Correct the first-person elision and remove the competing future-present distractor.",
    },
    "022": {
        "before": "Il m’a dit qu’il _____ demain.",
        "prefix": "La semaine dernière, il m’avait dit qu’il ",
        "suffix": " le lendemain.",
        "options": ["vient", "viendra", "viendrait", "est venu"],
        "key": 2,
        "reason": "Make the past reporting frame and next-day time reference explicit.",
    },
    "037": {
        "before": "Le matin, je bois un _____.",
        "options": ["boisson", "café", "fromage", "poisson"],
        "key": 1,
        "reason": "Establish café as the masculine singular beverage compatible with boire.",
    },
    "042": {
        "before": "Le ciel est _____ aujourd’hui.",
        "prefix": "À midi, par un temps clair et sans nuages, le ciel est ",
        "suffix": ".",
        "options": ["bleu", "rouge", "vert", "noir"],
        "key": 0,
        "reason": "Constrain the sky description so that bleu is uniquely appropriate.",
    },
    "062": {
        "before": "Il a envoyé une _____ pour confirmer sa présence.",
        "prefix": "Il a envoyé une ",
        "suffix": " pour convier ses amis à son anniversaire.",
        "options": ["invitation", "invention", "inversion", "invasion"],
        "key": 0,
        "target": "vocabulary_in_context.local_meaning",
        "reason": "Use invitation to invite guests, and tag lexical meaning rather than digital technology.",
    },
}


def plain_gap_text(blocks):
    return "".join(
        run.get("text", "_____") if run.get("type") != "gap" else "_____"
        for block in blocks
        for run in block.get("runs", [])
    )


def normalized(text):
    return re.sub(r"\s+", " ", text.replace("’", "'")).strip()


async def apply_approved_corrections(db, actor_id, *, commit=True):
    actor = await db.get(User, actor_id)
    if not actor or not actor.is_active or actor.role != UserRole.ADMIN:
        raise AppException("An active administrator is required", "FORBIDDEN", 403)
    reports = []
    for number, correction in CORRECTIONS.items():
        external = "USR:CE:001:Q:B:" + number
        qid = await db.scalar(
            select(Question.id).where(Question.external_id == external).with_for_update()
        )
        if not qid:
            raise AppException("A correction source is missing", "CORRECTION_SOURCE_CHANGED", 409)
        if await db.scalar(
            select(AuditEvent.id)
            .where(
                AuditEvent.action == "approved_publication_correction", AuditEvent.entity_id == qid
            )
            .limit(1)
        ):
            reports.append({"external_id": external, "outcome": "already_corrected"})
            continue
        q = await QuestionLifecycleService.get_question_with_relations(db, qid)
        doc = q.stimulus
        options = sorted(q.options, key=lambda option: option.order_index)
        if (
            q.status != "draft"
            or not doc
            or normalized(plain_gap_text(doc.content_blocks or []))
            != normalized(correction["before"])
            or [o.content for o in options] != correction["options"]
        ):
            raise AppException(
                "The approved correction source changed; preserve the author's work",
                "CORRECTION_SOURCE_CHANGED",
                409,
            )
        if (
            await db.scalar(select(func.count(Question.id)).where(Question.stimulus_id == doc.id))
            != 1
        ):
            raise AppException(
                "The correction document is shared with other questions",
                "CORRECTION_SCOPE_CHANGED",
                409,
            )
        old = {
            "question_version": q.version,
            "stimulus_version": doc.version,
            "text": doc.content_text,
            "options": [
                {"id": str(o.id), "content": o.content, "is_correct": o.is_correct} for o in options
            ],
        }
        await BankContentService._question_version(
            db, SimpleNamespace(question_id=q.id, version=q.version), actor_id
        )
        q.version += 1
        await db.flush()
        if "prefix" in correction:
            blocks = copy.deepcopy(doc.content_blocks)
            if len(blocks) != 1:
                raise AppException(
                    "Unexpected correction document structure", "CORRECTION_SOURCE_CHANGED", 409
                )
            gap = next(run for run in blocks[0]["runs"] if run["type"] == "gap")
            blocks[0]["runs"] = [
                {"type": "text", "text": correction["prefix"], "marks": []},
                gap,
                {"type": "text", "text": correction["suffix"], "marks": []},
            ]
            presentation = copy.deepcopy(doc.student_presentation)
            presentation["markdown"] = (
                correction["prefix"]
                + presentation["gap_tokens"][0]["markdown_token"]
                + correction["suffix"]
                + "\n"
            )
            await BankContentService.revise_stimulus(
                db,
                doc.id,
                StimulusPatch(
                    expected_version=doc.version,
                    content_blocks=blocks,
                    student_presentation=presentation,
                ),
                actor_id,
            )
        updated_options = [
            {
                "id": o.id,
                "content": correction.get("replacement", {}).get(o.content, o.content),
                "order_index": i,
                "is_correct": i == correction["key"],
                "explanation": o.explanation,
                "misconception_type": o.misconception_type,
                "distractor_rationale": o.distractor_rationale,
            }
            for i, o in enumerate(options)
        ]
        tags = [
            {
                "skill_id": t.skill_id,
                "role": getattr(t.role, "value", t.role),
                "weight": t.weight,
                "context": {
                    **t.context,
                    "basis": "REVIEWED",
                    "confirmation_method": "USER_BULK",
                    "evidence_quote": plain_gap_text(doc.content_blocks)
                    + " / "
                    + " / ".join(o["content"] for o in updated_options),
                },
            }
            for t in q.skill_tags
        ]
        if correction.get("target"):
            skill = await db.scalar(
                select(Skill).where(
                    Skill.taxonomy_version_id == uuid.UUID(VERSION_ID),
                    Skill.code == correction["target"],
                )
            )
            tags = [
                {
                    "skill_id": skill.id,
                    "role": "primary",
                    "weight": 1,
                    "context": {
                        **tags[0]["context"],
                        "evidence_type": "DIRECT",
                        "rationale": "Le contexte d'anniversaire impose invitation pour convier des amis. Invention, inversion et invasion ne désignent pas ce message; aucune connaissance technique du numérique n'est nécessaire.",
                    },
                }
            ]
        updated = await AdminContentService.update_question(
            db,
            q.id,
            AdminStandaloneQuestionUpdate(
                expected_version=q.version, options=updated_options, skill_tags=tags
            ),
            actor_id,
        )
        await AuditService.log_event(
            db,
            actor_id,
            "approved_publication_correction",
            "question",
            q.id,
            {
                "reason": correction["reason"],
                "before": old,
                "after": {
                    "question_version": updated.version,
                    "stimulus_version": doc.version,
                    "text": doc.content_text,
                    "options": [{**option, "id": str(option["id"])} for option in updated_options],
                },
                "confirmation": "user_approved_versioned_correction",
                "independent_item_review": False,
            },
        )
        reports.append(
            {
                "external_id": external,
                "outcome": "corrected",
                "previous_version": old["question_version"],
                "version": updated.version,
                "reason": correction["reason"],
            }
        )
    if commit:
        await db.commit()
    return reports
