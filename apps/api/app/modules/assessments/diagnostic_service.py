"""Adaptive reading diagnostic engine (MST-lite).

Selects questions one at a time for a diagnostic attempt, estimates the
student's ability between items, and decides when to stop. The pool contains published single-choice questions tagged with an active,
assessable skill for the selected modality in the active taxonomy, targeting A1-C2. Unversioned
reasoning tags remain supported until a taxonomy is activated.

Estimation model: 1PL (Rasch) MAP with a fixed normal prior around the
config's ``initial_theta``; standard error comes from observed information.
Item difficulty maps the bank's 1-5 ``Question.difficulty`` onto the logit
scale. Selection maximizes Fisher information with a skill-coverage bonus;
the first ``anchor_items`` are a deterministic difficulty spread so early
estimates do not depend on randomness.
"""

from __future__ import annotations

import math
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import ColumnElement, Select, or_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.admin.enums import TaxonomyLifecycleStatus
from app.modules.admin.models import SkillModality, TaxonomyVersion
from app.modules.assessments.models import (
    AttemptDeliveredItem,
    Question,
    QuestionSkillTag,
    Skill,
    Stimulus,
)
from app.modules.assessments.schemas import AdaptiveDiagnosticConfig

DIAGNOSTIC_BANDS: tuple[str, ...] = ("A1", "A2", "B1", "B2", "C1", "C2")

# Question.difficulty is a 1-5 scale; map it to logits centered at 3.
DIFFICULTY_CENTER = 3.0
DIFFICULTY_LOGIT_SCALE = 0.9

# Fixed prior standard deviation around config.initial_theta.
PRIOR_SD = 1.2


def diagnostic_pool_where(modality: str = "reading") -> list[ColumnElement[bool]]:
    """Return WHERE clauses identifying a question as part of the reading pool.

    Shared by the publish CLI and the adaptive selection engine so the bank
    definition can never drift between them.
    """
    active_release = select(TaxonomyVersion.id).where(
        TaxonomyVersion.status == TaxonomyLifecycleStatus.ACTIVE
    )
    reading_skill = select(SkillModality.skill_id).where(SkillModality.modality == modality)
    reasoning_tag_exists = (
        select(QuestionSkillTag.question_id)
        .join(Skill, Skill.id == QuestionSkillTag.skill_id)
        .where(
            QuestionSkillTag.question_id == Question.id,
            Skill.is_active.is_(True),
            Skill.is_assessable.is_(True),
            or_(
                Skill.taxonomy_version_id.in_(active_release) & Skill.id.in_(reading_skill),
                # Unversioned installations remain usable before a catalog is activated.
                (Skill.taxonomy_version_id.is_(None))
                & ~active_release.exists()
                & (Skill.domain == ("reasoning" if modality == "reading" else "listening")),
            ),
        )
        .exists()
    )
    reading_stimulus = or_(
        Question.stimulus_id.is_(None),
        Question.stimulus_id.in_(select(Stimulus.id).where(Stimulus.modality == "reading")),
    )
    return [
        reasoning_tag_exists,
        reading_stimulus
        if modality == "reading"
        else Question.stimulus_id.in_(select(Stimulus.id).where(Stimulus.modality == "listening")),
        Question.response_type == "single_choice",
        Question.target_cefr.in_(DIAGNOSTIC_BANDS),
    ]


def reading_pool_statement(*, statuses: tuple[str, ...]) -> Select[Any]:
    """Build a SELECT of reading-pool questions restricted to given statuses."""
    stmt = select(Question).where(
        *diagnostic_pool_where(),
        Question.status.in_(statuses),
    )
    return stmt


def _pool_eager_options():
    return (
        selectinload(Question.options),
        selectinload(Question.skill_tags),
        selectinload(Question.stimulus),
    )


async def load_reading_pool(
    db: AsyncSession,
    *,
    statuses: tuple[str, ...] = ("published",),
    exclude_question_ids: set[uuid.UUID] | None = None,
) -> list[Question]:
    """Load reading-pool questions for the given statuses, optionally excluding ids."""
    stmt = (
        reading_pool_statement(statuses=statuses)
        .options(*_pool_eager_options())
        .order_by(Question.target_cefr, Question.difficulty, Question.id)
    )
    if exclude_question_ids:
        stmt = stmt.where(Question.id.notin_(exclude_question_ids))
    result = await db.execute(stmt)
    return list(result.scalars().all())


@dataclass
class DiagnosticCandidate:
    """Selection metadata; documents and answer keys are loaded only after selection."""

    id: uuid.UUID
    version: int
    target_cefr: str
    difficulty: int
    bank_payload: dict[str, Any]
    skill_tags: list[QuestionSkillTag]
    requires_group: bool = False


def playable_media_url(value: str | None) -> bool:
    if not value:
        return False
    try:
        url = urlsplit(value)
        return bool(
            url.hostname
            and not url.username
            and not url.password
            and (
                url.scheme == "https"
                or (url.scheme == "http" and url.hostname in ("localhost", "127.0.0.1"))
            )
        )
    except ValueError:
        return False


async def listening_stimuli_with_audio(db: AsyncSession) -> set[uuid.UUID]:
    """Match published CO items to the audio revisions available to candidates."""
    from app.modules.admin.models import MediaAsset
    from app.modules.assessments.bank_models import QuestionBankAsset, QuestionBankRevision

    stimuli = (
        await db.execute(
            select(
                Stimulus.id,
                Stimulus.content_blocks,
                Stimulus.media_url,
                Stimulus.student_presentation,
            ).where(
                Stimulus.id.in_(
                    select(Question.stimulus_id).where(
                        *diagnostic_pool_where("listening"), Question.status == "published"
                    )
                )
            )
        )
    ).all()
    playable = set()
    references = {}
    for stimulus in stimuli:
        audio = {
            (b["asset"]["id"], b["asset"]["revision"])
            for b in stimulus.content_blocks or []
            if b.get("type") == "audio" and b.get("audience") == "CANDIDATE" and b.get("asset")
        }
        if audio:
            references[stimulus.id] = audio
        elif not stimulus.student_presentation and playable_media_url(stimulus.media_url):
            playable.add(stimulus.id)
    if references:
        pairs = set.union(*references.values())
        available = set(
            (
                await db.execute(
                    select(QuestionBankAsset.external_id, QuestionBankAsset.source_revision)
                    .join(MediaAsset, MediaAsset.id == QuestionBankAsset.media_asset_id)
                    .join(
                        QuestionBankRevision,
                        (QuestionBankRevision.entity_kind == "assets")
                        & (QuestionBankRevision.external_id == QuestionBankAsset.external_id)
                        & (
                            QuestionBankRevision.source_revision
                            == QuestionBankAsset.source_revision
                        ),
                    )
                    .where(
                        tuple_(
                            QuestionBankAsset.external_id, QuestionBankAsset.source_revision
                        ).in_(pairs),
                        MediaAsset.is_public.is_(False),
                        MediaAsset.content_type.like("audio/%"),
                    )
                )
            )
            .tuples()
            .all()
        )
        playable.update(
            identity for identity, required in references.items() if required <= available
        )
    return playable


async def load_diagnostic_candidates(
    db: AsyncSession, excluded: set[uuid.UUID], modality: str
) -> list[DiagnosticCandidate]:
    from app.modules.assessments.bank_models import QuestionGroupQuestion

    playable = None
    if modality == "listening":
        playable = await listening_stimuli_with_audio(db)
        if not playable:
            return []
    rows = (
        await db.execute(
            select(
                select(QuestionGroupQuestion.question_id)
                .where(QuestionGroupQuestion.question_id == Question.id)
                .exists()
                .label("requires_group"),
                Question.id,
                Question.version,
                Question.target_cefr,
                Question.difficulty,
                Question.bank_payload["targets"].label("targets"),
            )
            .where(
                *diagnostic_pool_where(modality),
                Question.status == "published",
                Question.id.not_in(excluded),
                *([Question.stimulus_id.in_(playable)] if playable is not None else []),
            )
            .order_by(Question.target_cefr, Question.difficulty, Question.id)
        )
    ).all()
    if not rows:
        return []
    tags = (
        await db.scalars(
            select(QuestionSkillTag).where(
                QuestionSkillTag.question_id.in_([row.id for row in rows])
            )
        )
    ).all()
    by_question: dict[uuid.UUID, list[QuestionSkillTag]] = {}
    for tag in tags:
        by_question.setdefault(tag.question_id, []).append(tag)
    return [
        DiagnosticCandidate(
            row.id,
            row.version,
            row.target_cefr,
            row.difficulty,
            {"targets": row.targets or []},
            by_question.get(row.id, []),
            row.requires_group,
        )
        for row in rows
    ]


def viable_unit_sizes(sizes: list[int], minimum: int, budget: int) -> set[int]:
    """Select a unit only when some combination of remaining units can finish the phase."""
    unique = set(sizes)
    if minimum <= 0:
        return unique
    viable = set()
    for first in unique:
        remaining = sizes.copy()
        remaining.remove(first)
        totals = {first}
        for size in remaining:
            if any(total >= minimum for total in totals):
                break
            totals.update(total + size for total in tuple(totals) if total + size <= budget)
        if any(total >= minimum for total in totals):
            viable.add(first)
    return viable


async def diagnostic_units(db, pool, budget, minimum=0):
    """Keep complete, published bank groups within the remaining section budget."""
    from app.modules.assessments.candidate_context import assembly_key, group_contexts

    contexts = await group_contexts(db, pool, selection_only=True)
    units = {}
    for candidate in pool:
        if not candidate.requires_group or str(candidate.id) in contexts:
            units.setdefault(assembly_key(candidate, contexts), []).append(candidate)
    eligible = {}
    for key, unit in units.items():
        if len(unit) > budget:
            continue
        bundle = contexts.get(str(unit[0].id))
        if bundle and bundle.get("assembly_policy") == "KEEP_TOGETHER":
            members = {(str(q.id), q.version) for q in unit}
            if any((m["id"], m["version"]) not in members for m in bundle["questions"]):
                continue
        eligible[key] = unit
    sizes = viable_unit_sizes([len(unit) for unit in eligible.values()], minimum, budget)
    return {key: unit for key, unit in eligible.items() if len(unit) in sizes}, contexts


async def listening_bank_ready(db: AsyncSession, config: AdaptiveDiagnosticConfig) -> bool:
    pool = await load_diagnostic_candidates(db, set(), "listening")
    if len(pool) < config.min_items:
        return False
    units, _ = await diagnostic_units(db, pool, config.max_items, config.min_items)
    return bool(units)


async def load_delivered_items(
    db: AsyncSession, attempt_id: uuid.UUID
) -> list[AttemptDeliveredItem]:
    """Load the attempt's delivery log in order with questions fully loaded."""
    stmt = (
        select(AttemptDeliveredItem)
        .where(AttemptDeliveredItem.attempt_id == attempt_id)
        .order_by(AttemptDeliveredItem.order_index)
        .options(
            selectinload(AttemptDeliveredItem.question).selectinload(Question.options),
            selectinload(AttemptDeliveredItem.question)
            .selectinload(Question.skill_tags)
            .selectinload(QuestionSkillTag.skill),
            selectinload(AttemptDeliveredItem.question).selectinload(Question.stimulus),
        )
    )
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def load_delivered_questions(db: AsyncSession, attempt_id: uuid.UUID) -> list[Question]:
    """Load delivered questions in delivery order with grading dependencies."""
    items = await load_delivered_items(db, attempt_id)
    return [item.question for item in items]


def difficulty_to_logit(difficulty: int) -> float:
    """Map the bank's 1-5 difficulty integer onto the logit (theta) scale."""
    return (float(difficulty) - DIFFICULTY_CENTER) * DIFFICULTY_LOGIT_SCALE


def item_logit(question: Question | DiagnosticCandidate) -> float:
    """Use the authored CEFR target and the difficulty within that band."""
    band = DIAGNOSTIC_BANDS.index(str(question.target_cefr))
    return (band - 2.5) * 0.8 + difficulty_to_logit(question.difficulty) * 0.3


def _sigmoid(x: float) -> float:
    if x >= 0.0:
        return 1.0 / (1.0 + math.exp(-x))
    exp_x = math.exp(x)
    return exp_x / (1.0 + exp_x)


def estimate_ability(
    outcomes: list[tuple[float, bool]],
    config: AdaptiveDiagnosticConfig,
) -> tuple[float, float]:
    """Estimate ability via 1PL (Rasch) MAP with a normal prior.

    ``outcomes`` pairs each item's logit difficulty with the observed
    correctness. Returns ``(theta, standard_error)``.
    """
    prior_precision = 1.0 / (PRIOR_SD * PRIOR_SD)
    theta = config.initial_theta

    for _ in range(50):
        gradient = -(theta - config.initial_theta) * prior_precision
        hessian = -prior_precision
        for difficulty_logit, correct in outcomes:
            p = _sigmoid(theta - difficulty_logit)
            gradient += (1.0 if correct else 0.0) - p
            hessian -= p * (1.0 - p)
        if hessian >= -1e-12:
            break
        step = gradient / hessian
        theta -= step
        if abs(step) < 1e-6:
            break

    theta = max(config.theta_min, min(config.theta_max, theta))

    info = prior_precision
    for difficulty_logit, _ in outcomes:
        p = _sigmoid(theta - difficulty_logit)
        info += p * (1.0 - p)
    se = 1.0 / math.sqrt(info) if info > 0 else float("inf")
    return theta, se


def should_stop(
    *,
    answered_count: int,
    standard_error: float,
    pool_exhausted: bool,
    config: AdaptiveDiagnosticConfig,
) -> bool:
    """Apply the configured stop rules (min/max items, SE threshold, pool)."""
    if pool_exhausted:
        return True
    if answered_count >= config.max_items:
        return True
    return answered_count >= config.min_items and standard_error <= config.se_stop


def _primary_skill_ids(question: Question | DiagnosticCandidate) -> set[uuid.UUID]:
    return {
        tag.skill_id
        for tag in question.skill_tags
        if str(getattr(tag.role, "value", tag.role) or "primary") == "primary"
    }


def question_skill_ids(question: Question | DiagnosticCandidate) -> set[uuid.UUID]:
    return {tag.skill_id for tag in question.skill_tags}


def select_anchor_question(
    remaining: Sequence[Question | DiagnosticCandidate],
    *,
    delivered_count: int,
    config: AdaptiveDiagnosticConfig,
) -> Question | DiagnosticCandidate | None:
    """Deterministic stage-1 pick: spread anchors evenly across the theta range."""
    if not remaining:
        return None
    step = (config.theta_max - config.theta_min) / config.anchor_items
    target = config.theta_min + (delivered_count + 0.5) * step

    def anchor_key(q: Question | DiagnosticCandidate) -> tuple[float, str]:
        return (abs(item_logit(q) - target), str(q.id))

    return min(remaining, key=anchor_key)


def select_next_question(
    pool: Sequence[Question | DiagnosticCandidate],
    *,
    delivered_ids: set[uuid.UUID],
    covered_skills: set[uuid.UUID],
    theta: float,
    config: AdaptiveDiagnosticConfig,
) -> Question | DiagnosticCandidate | None:
    """Pick the next question: anchors first, then info-gain x skill coverage."""
    remaining = [q for q in pool if q.id not in delivered_ids]
    if not remaining:
        return None

    if len(delivered_ids) < config.anchor_items:
        return select_anchor_question(
            remaining,
            delivered_count=len(delivered_ids),
            config=config,
        )

    best: Question | DiagnosticCandidate | None = None
    best_key: tuple[float, float, float] | None = None
    for q in remaining:
        difficulty_logit = item_logit(q)
        p = _sigmoid(theta - difficulty_logit)
        info = p * (1.0 - p)
        uncovered = 1.0 if (_primary_skill_ids(q) - covered_skills) else 0.0
        score = info * (1.0 + config.skill_coverage_weight * uncovered)
        # Deterministic tie-breaks: closer difficulty to theta, then stable id.
        key = (score, -abs(theta - difficulty_logit), -float(int(q.id.hex[:8], 16)))
        if best_key is None or key > best_key:
            best_key = key
            best = q
    return best


def outcome_is_correct(question: Question, selected_option_id: uuid.UUID | None) -> bool | None:
    """Resolve correctness of a single-choice answer against option flags."""
    if selected_option_id is None:
        return False
    for opt in question.options:
        if opt.id == selected_option_id:
            return bool(opt.is_correct)
    return False


def delivered_outcome(
    item: AttemptDeliveredItem, selected_option_id: uuid.UUID | None
) -> tuple[float, bool]:
    """Adaptive estimates use the difficulty and answer key captured at delivery."""
    meta = item.selection_meta or {}
    difficulty = meta.get("difficulty", item.question.difficulty)
    if "correct_option_ids" in meta:
        correct = (
            selected_option_id is not None and str(selected_option_id) in meta["correct_option_ids"]
        )
    else:
        correct = bool(outcome_is_correct(item.question, selected_option_id))
    return meta.get("difficulty_logit", difficulty_to_logit(difficulty)), correct


def delivered_only_view(assessment: Any, questions: list[Question]) -> Any:
    """Build a non-persisted assessment view exposing only delivered questions.

    Lets the scoring engine, learning hooks, and results rendering iterate a
    diagnostic attempt without touching the persisted sections relationship.
    """
    section = SimpleNamespace(
        id=uuid.uuid5(assessment.id, "diagnostic-section"),
        title="Diagnostic",
        instructions=None,
        order_index=0,
        duration_seconds=None,
        passage_text=None,
        media_url=None,
        questions=questions,
    )
    return SimpleNamespace(
        id=assessment.id,
        title=assessment.title,
        description=assessment.description,
        assessment_type=assessment.assessment_type,
        is_diagnostic=True,
        duration_seconds=assessment.duration_seconds,
        navigation_policy=assessment.navigation_policy,
        scoring_policy=assessment.scoring_policy,
        pass_percentage=assessment.pass_percentage,
        sections=[section],
    )
