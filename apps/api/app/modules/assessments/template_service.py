"""Publication preflight and transactional assembly of objective tests."""

import secrets
from collections import Counter, defaultdict
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi.encoders import jsonable_encoder
from pydantic import ValidationError
from sqlalchemy import func, or_, select

from app.core.exceptions import AppException
from app.modules.admin.enums import TaxonomyLifecycleStatus
from app.modules.admin.models import AssessmentVersion, QuestionVersion, TaxonomyVersion

from .assembler import (
    ALGORITHM,
    EXPOSURE_POLICY,
    Candidate,
    Unit,
    assemble,
    exposure_window,
    infeasible,
)
from .bank_models import QuestionGroupQuestion, StimulusVersion
from .candidate_context import assembly_key, group_contexts
from .diagnostic_service import listening_stimuli_with_audio
from .models import (
    AssessmentSection,
    AssessmentSectionQuestion,
    Attempt,
    AttemptDeliveredItem,
    Question,
    Skill,
)
from .playback_schedule import playback_pool, selected_schedule
from .published_metadata import FrozenQuestionMetadata
from .template_config import TemplateConfig


def check_template(row, config):
    if config.kind != "TEST_TEMPLATE":
        raise AppException(
            "Le profil officiel attend une validation éditoriale.",
            "SIMULATION_PROFILE_UNAPPROVED",
            409,
        )
    # The current candidate runner persists one selected_option_id per answer.
    if any(cell.response.value != "single_choice" for cell in config.cells):
        raise AppException(
            "Ce lecteur prend en charge les questions à choix unique.",
            "TEMPLATE_RESPONSE_UNSUPPORTED",
            422,
        )
    expected = {"reading": ["CE"], "listening": ["CO"], "mixed": ["CE", "CO"]}
    if config.sections != expected[row.assessment_type.value] or row.cefr_calibration:
        raise AppException(
            "Vérifiez les modalités et retirez tout étalonnage fixe.", "TEMPLATE_MODALITY", 422
        )


async def pool_for(db, config):
    rows = (
        await db.execute(
            select(Question, QuestionVersion)
            .join(
                QuestionVersion,
                (QuestionVersion.question_id == Question.id)
                & (QuestionVersion.version == Question.version),
            )
            .where(Question.status == "published", Question.tef_section.is_not(None))
            .order_by(Question.id)
        )
    ).all()
    groups = await group_contexts(db, [q for q, _ in rows], selection_only=True)
    grouped = set(await db.scalars(select(QuestionGroupQuestion.question_id)))
    active = set(
        await db.scalars(
            select(TaxonomyVersion.id).where(
                TaxonomyVersion.status == TaxonomyLifecycleStatus.ACTIVE
            )
        )
    )
    skills = {
        (str(s.id), s.code, s.taxonomy_version_id)
        for s in await db.scalars(select(Skill).where(Skill.is_active.is_(True)))
    }
    stimuli = set((await db.execute(select(StimulusVersion.id, StimulusVersion.stimulus_id))).all())
    playable = await listening_stimuli_with_audio(db) if "CO" in config.sections else set()
    units = defaultdict(list)
    invalid = set()
    for q, v in rows:
        group = groups.get(str(q.id))
        if q.id in grouped and not group:
            continue
        if group and group["assembly_policy"] == "UNKNOWN":
            continue
        key = ":".join(map(str, assembly_key(q, groups)))
        raw = v.snapshot_payload or {}
        try:
            meta = FrozenQuestionMetadata.model_validate(raw)
            enemies = tuple(
                UUID(s) for s in (raw.get("bank_payload") or {}).get("enemy_question_ids", [])
            )
        except ValidationError, ValueError, TypeError, AttributeError:
            invalid.add(key)
            continue
        if (
            meta.question_id != q.id
            or raw.get("question_type") != "single_choice"
            or len(raw.get("options") or []) < 2
            or sum(bool(o.get("is_correct")) for o in raw["options"]) != 1
            or raw.get("points") != 1
            or raw.get("penalty_points", 0) != 0
            or meta.version != q.version
            or meta.section not in config.sections
            or meta.taxonomy_version_id not in active
            or meta.stimulus_id != q.stimulus_id
            or any(
                (t.skill_id, t.skill_code, t.taxonomy_version_id) not in skills
                for t in meta.skill_tags
            )
            or (meta.stimulus_id and (meta.stimulus_version_id, meta.stimulus_id) not in stimuli)
            or (meta.section == "CO" and meta.stimulus_id not in playable)
        ):
            invalid.add(key)
            continue
        units[key].append(
            Candidate(
                q.id,
                v.id,
                meta.tef_section,
                meta.target_cefr.value,
                meta.difficulty,
                meta.response_type.value,
                tuple(t.skill_code for t in meta.skill_tags),
                meta.stimulus_id,
                meta.stimulus_version_id,
                group["_version_id"] if group else None,
                enemies,
            )
        )
    pool = []
    for key, items in units.items():
        if key in invalid or len({q.category[:2] for q in items}) != 1:
            continue
        context = groups.get(str(items[0].id))
        if context:
            order = {m["id"]: i for i, m in enumerate(context["questions"])}
            if context["assembly_policy"] == "KEEP_TOGETHER" and set(order) != {
                str(q.id) for q in items
            }:
                continue
            items.sort(key=lambda q: order[str(q.id)])
        pool.append(Unit(key, tuple(items)))
    return pool


async def check_readiness(db, row):
    config = TemplateConfig.model_validate(row.template_config)
    check_template(row, config)
    pool = await pool_for(db, config)
    for index, cell in enumerate(config.cells, 1):
        count = sum(q.matches(cell) for u in pool for q in u.members)
        if count < cell.count:
            raise AppException(
                f"Quota {index} · {count} question(s) disponible(s) pour {cell.count} demandée(s).",
                "ASSEMBLY_INFEASIBLE",
                409,
            )
    for skill, n in config.skills.items():
        if sum(skill in q.skills for u in pool for q in u.members) < n:
            raise AppException(
                f"Couverture insuffisante pour la compétence {skill}.", "ASSEMBLY_INFEASIBLE", 409
            )
    playback = await playback_pool(db, pool)
    for i in range(100):
        selected = assemble(config, pool, str(i), set(), Counter())
        selected_schedule(selected, playback, row.duration_seconds)


async def exposures(db, user_id):
    """Aggregate global delivery counts in SQL and load only the owner's recent pins."""
    counts = Counter(
        dict(
            (
                await db.execute(
                    select(AttemptDeliveredItem.question_id, func.count()).group_by(
                        AttemptDeliveredItem.question_id
                    )
                )
            ).all()
        )
    )
    fixed = (
        select(AssessmentSectionQuestion.question_id, func.count())
        .select_from(Attempt)
        .join(AssessmentSection, AssessmentSection.assessment_id == Attempt.assessment_id)
        .join(
            AssessmentSectionQuestion,
            AssessmentSectionQuestion.assessment_section_id == AssessmentSection.id,
        )
        .where(Attempt.form_snapshot.is_(None))
        .group_by(AssessmentSectionQuestion.question_id)
    )
    counts.update(dict((await db.execute(fixed)).all()))
    now = datetime.now(UTC)
    delivered = (
        select(AttemptDeliveredItem.id)
        .where(AttemptDeliveredItem.attempt_id == Attempt.id)
        .exists()
    )
    fixed_delivery = (
        select(AssessmentSectionQuestion.id)
        .join(
            AssessmentSection,
            AssessmentSection.id == AssessmentSectionQuestion.assessment_section_id,
        )
        .where(AssessmentSection.assessment_id == Attempt.assessment_id)
        .exists()
    )
    owner = select(Attempt.id).where(Attempt.user_id == user_id, or_(delivered, fixed_delivery))
    newest = owner.order_by(Attempt.started_at.desc(), Attempt.id).limit(10)
    recent = select(Attempt.id).where(
        Attempt.user_id == user_id,
        or_(
            Attempt.id.in_(newest),
            Attempt.started_at
            >= now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=30),
        ),
    )
    records = await db.execute(
        select(Attempt.id, Attempt.started_at, AssessmentVersion.sections_snapshot)
        .outerjoin(AssessmentVersion, Attempt.assessment_version_id == AssessmentVersion.id)
        .where(Attempt.id.in_(recent))
        .order_by(Attempt.started_at.desc(), Attempt.id)
    )
    identities = defaultdict(set)
    for aid, qid, sid, meta in await db.execute(
        select(
            AttemptDeliveredItem.attempt_id,
            Question.id,
            Question.stimulus_id,
            AttemptDeliveredItem.selection_meta,
        )
        .join(Question, Question.id == AttemptDeliveredItem.question_id)
        .where(AttemptDeliveredItem.attempt_id.in_(recent))
    ):
        identities[aid].add(qid)
        pin = (meta or {}).get("stimulus_id") or ((meta or {}).get("question") or {}).get(
            "stimulus_id"
        )
        if pin or sid:
            identities[aid].add(UUID(pin) if pin else sid)
    fixed_links = await db.execute(
        select(
            Attempt.id,
            Question.id,
            Question.stimulus_id,
            QuestionVersion.snapshot_payload["stimulus_id"].as_string(),
        )
        .select_from(Attempt)
        .join(AssessmentSection, AssessmentSection.assessment_id == Attempt.assessment_id)
        .join(
            AssessmentSectionQuestion,
            AssessmentSectionQuestion.assessment_section_id == AssessmentSection.id,
        )
        .join(Question, Question.id == AssessmentSectionQuestion.question_id)
        .outerjoin(
            QuestionVersion, QuestionVersion.id == AssessmentSectionQuestion.question_version_id
        )
        .where(Attempt.id.in_(recent), Attempt.form_snapshot.is_(None))
    )
    for aid, qid, sid, pin in fixed_links:
        identities[aid].add(qid)
        if pin or sid:
            identities[aid].add(UUID(pin) if pin else sid)
    history = []
    for aid, started, sections in records:
        identities[aid].update(UUID(q["id"]) for s in sections or [] for q in s["questions"])
        if identities[aid]:
            history.append((started, identities[aid]))
    return exposure_window(history, now), counts


def log_form(db, attempt):
    for index, item in enumerate(attempt.form_snapshot["items"]):
        db.add(
            AttemptDeliveredItem(
                attempt_id=attempt.id,
                question_id=UUID(item["id"]),
                order_index=index,
                stage=1,
                delivered_at=attempt.started_at,
                selection_meta={
                    "question_version_id": item["revision"],
                    "question_group_version_id": item["group_version"],
                    "stimulus_id": item["stimulus"],
                    "stimulus_version_id": item["stimulus_version"],
                    "modality": "reading" if item["category"].startswith("CE") else "listening",
                },
            )
        )


async def freeze_form(db, row, version, user_id):
    if not version or not version.template_config or row.template_config != version.template_config:
        raise infeasible("version")
    config = TemplateConfig.model_validate(version.template_config)
    check_template(row, config)
    pool = await pool_for(db, config)
    excluded, counts = await exposures(db, user_id)
    seed = secrets.token_hex(32)
    selected = assemble(config, pool, seed, excluded, counts)
    return jsonable_encoder(
        {
            "seed": seed,
            "algorithm": ALGORITHM,
            "exposure_policy": EXPOSURE_POLICY,
            "template_version": version.version,
            "template": version.template_config,
            "blueprint_id": version.id,
            "duration_seconds": version.duration_seconds,
            "navigation_policy": version.navigation_policy,
            "scoring_policy": version.scoring_policy,
            "evidence_policy": "glps-evidence-v1",
            "relaxations": [],
            "playback_events": selected_schedule(
                selected, await playback_pool(db, selected), version.duration_seconds
            ),
            "choices": {},
            "eligibility": [
                {
                    "key": u.key,
                    "members": [{"revision": q.revision, "count": counts[q.id]} for q in u.members],
                }
                for u in pool
                if all(q.id not in excluded and q.stimulus not in excluded for q in u.members)
            ],
            "bundles": [u.key for u in selected],
            "items": [asdict(q) for u in selected for q in u.members],
        }
    )
