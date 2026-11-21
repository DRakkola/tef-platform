"""Read-only editorial proposals, bound to known immutable source records."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, JsonValue
from sqlalchemy import select, tuple_
from sqlalchemy.orm import selectinload

from app.core.exceptions import AppException
from app.modules.admin.bank_import_mapping import question_fields
from app.modules.admin.diagnostic_proposals import build_question_proposal, fingerprint
from app.modules.admin.diagnostic_tagging import is_diagnostic
from app.modules.admin.diagnostic_taxonomy import (
    VERSION_ID,
    DiagnosticTagContext,
    build_diagnostic_catalog,
)
from app.modules.admin.enums import TaxonomyLifecycleStatus
from app.modules.admin.models import TaxonomyVersion
from app.modules.assessments.bank_models import QuestionBankRevision
from app.modules.assessments.models import Question, QuestionSkillTag, Skill, Stimulus


@lru_cache(maxsize=1)
def source_fingerprints():
    return json.loads(
        (Path(__file__).parent / "seed/diagnostic_source_fingerprints.json").read_text(
            encoding="utf-8"
        )
    )


class ProposalTag(BaseModel):
    skill_id: uuid.UUID
    skill_code: str
    skill_name: str
    taxonomy_version_id: uuid.UUID
    dimension: str
    role: Literal["primary", "secondary"]
    weight: float = Field(gt=0, le=1)
    context: DiagnosticTagContext


class ReferenceOption(BaseModel):
    id: uuid.UUID
    content: str
    order_index: int
    is_correct: bool


class ReferenceTag(BaseModel):
    skill_id: uuid.UUID
    role: str
    weight: float
    context: dict[str, JsonValue] | None


class EditorReference(BaseModel):
    prompt: str
    instructions: str | None
    response_type: str
    task_type_id: uuid.UUID | None
    stimulus_id: uuid.UUID | None
    stimulus_version: int | None
    options: list[ReferenceOption]
    skill_tags: list[ReferenceTag]


class ReviewProposal(BaseModel):
    question_id: uuid.UUID
    question_version: int
    taxonomy_version_id: uuid.UUID
    source_record_sha256: str
    applicable: bool
    reasons: list[str]
    flags: list[str]
    reference: EditorReference
    tags: list[ProposalTag]


def editor_reference(question):
    def role(tag):
        return getattr(tag.role, "value", str(tag.role))

    return {
        "prompt": question.prompt,
        "instructions": question.instructions or None,
        "response_type": question.response_type,
        "task_type_id": str(question.task_type_id) if question.task_type_id else None,
        "stimulus_id": str(question.stimulus_id) if question.stimulus_id else None,
        "stimulus_version": question.stimulus.version if question.stimulus else None,
        "options": [
            {
                "id": str(o.id),
                "content": o.content,
                "order_index": o.order_index,
                "is_correct": o.is_correct,
            }
            for o in sorted(question.options, key=lambda o: o.order_index)
        ],
        "skill_tags": [
            {"skill_id": str(t.skill_id), "role": role(t), "weight": t.weight, "context": t.context}
            for t in sorted(question.skill_tags, key=lambda t: str(t.skill_id))
        ],
    }


@dataclass
class ReviewBatch:
    questions: dict
    release: TaxonomyVersion | None
    registries: dict
    materials: dict
    targets: dict


async def load_review_batch(db, question_ids, *, lock=False):
    statement = (
        select(Question)
        .where(Question.id.in_(question_ids))
        .order_by(Question.id)
        .options(
            selectinload(Question.options),
            selectinload(Question.stimulus),
            selectinload(Question.task_type),
            selectinload(Question.skill_tags).selectinload(QuestionSkillTag.skill),
        )
    )
    if lock:
        statement = statement.with_for_update(of=Question)
    questions = {q.id: q for q in (await db.scalars(statement)).all()}
    release_query = select(TaxonomyVersion).where(TaxonomyVersion.id == uuid.UUID(VERSION_ID))
    if lock:
        release_query = release_query.with_for_update(read=True)
    release = await db.scalar(release_query)
    rows = (
        await db.scalars(
            select(QuestionBankRevision).where(
                QuestionBankRevision.entity_kind == "questions",
                QuestionBankRevision.target_id.in_(question_ids),
            )
        )
    ).all()
    registries = {(r.external_id, r.source_revision, r.target_id): r for r in rows}
    refs = set()
    for row in rows:
        known = source_fingerprints()["questions"].get(row.external_id)
        if not known or row.source_revision != known["revision"]:
            continue
        source = row.canonical_payload.get("record") or {}
        refs.update(
            (t["stimulus"]["id"], t["stimulus"]["revision"]) for t in source.get("targets", [])
        )
        refs.update(
            (o["stimulus_target"]["stimulus"]["id"], o["stimulus_target"]["stimulus"]["revision"])
            for o in source.get("options", [])
            if o.get("stimulus_target")
        )
    material_query = (
        select(QuestionBankRevision, Stimulus)
        .join(Stimulus, Stimulus.id == QuestionBankRevision.target_id)
        .where(
            QuestionBankRevision.entity_kind == "stimuli",
            tuple_(QuestionBankRevision.external_id, QuestionBankRevision.source_revision).in_(
                refs
            ),
        )
        .order_by(Stimulus.id)
    )
    if lock:
        material_query = material_query.with_for_update(read=True, of=Stimulus)
    materials = (
        {
            (r.external_id, r.source_revision): (r, stimulus)
            for r, stimulus in (await db.execute(material_query)).all()
        }
        if refs
        else {}
    )
    targets_query = (
        select(Skill).where(Skill.taxonomy_version_id == uuid.UUID(VERSION_ID)).order_by(Skill.id)
    )
    if lock:
        targets_query = targets_query.with_for_update(read=True)
    targets = {skill.code: skill for skill in (await db.scalars(targets_query)).all()}
    return ReviewBatch(questions, release, registries, materials, targets)


async def review_proposal(
    db,
    question_id: uuid.UUID,
    *,
    batch: ReviewBatch | None = None,
    allow_existing_targets: bool = False,
) -> ReviewProposal:
    question = (
        batch.questions.get(question_id)
        if batch
        else await db.scalar(
            select(Question)
            .where(Question.id == question_id)
            .options(
                selectinload(Question.options),
                selectinload(Question.stimulus),
                selectinload(Question.task_type),
                selectinload(Question.skill_tags).selectinload(QuestionSkillTag.skill),
            )
        )
    )
    if not question:
        raise AppException("Question not found", "NOT_FOUND", 404)
    known = source_fingerprints()["questions"].get(question.external_id)
    if not known:
        raise AppException(
            "No prepared proposal for this question; use the skill picker",
            "PROPOSAL_NOT_AVAILABLE",
            404,
        )
    release = batch.release if batch else await db.get(TaxonomyVersion, uuid.UUID(VERSION_ID))
    if not release or release.status not in (
        TaxonomyLifecycleStatus.DRAFT,
        TaxonomyLifecycleStatus.ACTIVE,
    ):
        raise AppException(
            "Stage the diagnostic release before loading its proposals",
            "DIAGNOSTIC_RELEASE_UNAVAILABLE",
            409,
        )
    registry = (
        batch.registries.get((question.external_id, known["revision"], question.id))
        if batch
        else await db.scalar(
            select(QuestionBankRevision).where(
                QuestionBankRevision.entity_kind == "questions",
                QuestionBankRevision.external_id == question.external_id,
                QuestionBankRevision.source_revision == known["revision"],
                QuestionBankRevision.target_id == question.id,
            )
        )
    )
    source = registry.canonical_payload.get("record") if registry else None
    if not source or fingerprint(source) != known["sha256"]:
        raise AppException(
            "The registered source does not match this prepared proposal",
            "PROPOSAL_SOURCE_MISMATCH",
            409,
        )
    refs = {(t["stimulus"]["id"], t["stimulus"]["revision"]) for t in source["targets"]}
    refs.update(
        (o["stimulus_target"]["stimulus"]["id"], o["stimulus_target"]["stimulus"]["revision"])
        for o in source["options"]
        if o.get("stimulus_target")
    )
    materials = (
        [batch.materials[ref] for ref in sorted(refs) if ref in batch.materials]
        if batch
        else (
            (
                await db.execute(
                    select(QuestionBankRevision, Stimulus)
                    .join(Stimulus, Stimulus.id == QuestionBankRevision.target_id)
                    .where(
                        QuestionBankRevision.entity_kind == "stimuli",
                        tuple_(
                            QuestionBankRevision.external_id, QuestionBankRevision.source_revision
                        ).in_(refs),
                    )
                )
            ).all()
            if refs
            else []
        )
    )
    stimuli = {}
    reasons = []
    for row, current in materials:
        key = (row.external_id, row.source_revision)
        record = row.canonical_payload.get("record")
        if not record or fingerprint(record) != source_fingerprints()["stimuli"].get(
            f"{key[0]}@{key[1]}"
        ):
            raise AppException(
                "A registered source document differs from the prepared material",
                "PROPOSAL_SOURCE_MISMATCH",
                409,
            )
        stimuli[key] = record
        if current.version != row.target_version:
            reasons.append(
                f"Le document « {current.title} » a changé. Révisez les cibles manuellement dans son nouveau contexte."
            )
    if set(stimuli) != refs:
        raise AppException(
            "The proposal's complete document context is unavailable",
            "PROPOSAL_CONTEXT_MISSING",
            409,
        )
    proposal = build_question_proposal(source, stimuli)
    if question.status not in ("draft", "rejected") or question.is_live_delivered:
        reasons.append(
            "Créez une version de travail avant de modifier les cibles de cette question."
        )
    expected, options = question_fields(source, question.id)
    if (
        question.source_revision != known["revision"]
        or question.bank_payload != source
        or any(
            getattr(question, name) != expected[name]
            for name in ("prompt", "instructions", "response_type")
        )
        or [
            {
                "id": str(o.id),
                "content": o.content,
                "order_index": o.order_index,
                "is_correct": o.is_correct,
            }
            for o in sorted(question.options, key=lambda o: o.order_index)
        ]
        != [
            {
                "id": str(o["id"]),
                "content": o["content"],
                "order_index": o["order_index"],
                "is_correct": o["is_correct"],
            }
            for o in options
        ]
        or question.scoring_payload != expected["scoring_payload"]
    ):
        reasons.append(
            "La question ou ses réponses ont été modifiées depuis la source préparée. Conservez votre travail et choisissez les cibles manuellement."
        )
    if question.task_type and question.task_type.modality != "reading":
        reasons.append("Cette proposition concerne la compréhension écrite.")
    source_tags = source["metadata"]["skill_tags"]
    weights = source["metadata"]["additional_metadata"].get("skill_weights", {})
    actual = [
        (t.skill.code, getattr(t.role, "value", str(t.role)), t.weight)
        for t in question.skill_tags
        if t.skill
    ]
    original = [(t["code"], t["role"].lower(), weights.get(t["code"], 1.0)) for t in source_tags]
    if not allow_existing_targets and (
        any(is_diagnostic(t) or t.context for t in question.skill_tags)
        or sorted(actual) != sorted(original)
    ):
        reasons.append(
            "Des cibles ont déjà été préparées ou modifiées. Elles ne seront pas remplacées par cette proposition."
        )
    definitions = {s["code"]: s for s in build_diagnostic_catalog()["skills"]}
    codes = [t["skill_code"] for t in proposal["proposed_tags"]]
    targets = (
        {code: batch.targets[code] for code in codes if code in batch.targets}
        if batch
        else {
            s.code: s
            for s in (
                await db.scalars(
                    select(Skill).where(
                        Skill.taxonomy_version_id == release.id, Skill.code.in_(codes)
                    )
                )
            ).all()
        }
    )
    if set(targets) != set(codes) or any(
        not s.is_active or not s.is_assessable for s in targets.values()
    ):
        raise AppException(
            "The diagnostic targets are unavailable in the staged release",
            "PROPOSAL_TARGET_UNAVAILABLE",
            409,
        )
    if any(
        targets[c].name != definitions[c]["name"]
        or targets[c].description != definitions[c]["description"]
        for c in codes
    ):
        reasons.append(
            "La définition des cibles a changé depuis la préparation. Utilisez le référentiel actuel pour une révision manuelle."
        )
    tags = [
        ProposalTag(
            skill_id=targets[t["skill_code"]].id,
            skill_code=t["skill_code"],
            skill_name=targets[t["skill_code"]].name,
            taxonomy_version_id=release.id,
            dimension=targets[t["skill_code"]].dimension.value,
            role=t["role"],
            weight=t["weight"],
            context=DiagnosticTagContext.model_validate(t["context"]),
        )
        for t in proposal["proposed_tags"]
    ]
    return ReviewProposal(
        question_id=question.id,
        question_version=question.version,
        taxonomy_version_id=release.id,
        source_record_sha256=known["sha256"],
        applicable=not reasons,
        reasons=reasons,
        flags=proposal["flags"],
        reference=editor_reference(question),
        tags=tags,
    )
