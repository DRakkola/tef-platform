"""Student simulation orchestration over the existing assessment and production engines."""

import datetime as dt
import uuid

from sqlalchemy import select

from app.core.exceptions import AppException
from app.modules.admin.models import AssessmentVersion, WritingTaskVersion
from app.modules.admin.speaking_scenario_models import SpeakingScenario
from app.modules.assessments.enums import AssessmentType, AttemptStatus, CEFRLevel
from app.modules.assessments.models import Assessment, Attempt, AttemptAnswer, AttemptScore
from app.modules.billing.assessment_quotes import bind_quote,confirmation_id,changed
from app.modules.billing.learning_access import LearningAccess, utc
from app.modules.billing.learning_access_models import LearningUsage
from app.modules.billing.simulation_access import (
    COMPONENT_FEATURE,
    component_decision,
    full_quote,
    quote_line,
    reserve_components,
)
from app.modules.learning.journey_models import ProductionFeedbackJob, SimulationPart, SimulationRun
from app.modules.speaking.enums import SpeakingEvaluatorType, SpeakingExamState
from app.modules.speaking.models import SpeakingEvaluation, SpeakingExam
from app.modules.writing.enums import (
    CorrectionProviderType,
    WritingAttemptStatus,
    WritingCorrectionStatus,
    WritingTaskType,
)
from app.modules.writing.models import (
    WritingAttempt,
    WritingCorrection,
    WritingSubmission,
    WritingTask,
)

LABELS = {
    "comprehension": "Lecture et écoute",
    "writing_a": "Écriture · Section A",
    "writing_b": "Écriture · Section B",
    "speaking": "Expression orale",
}


async def comprehension_mock(db, assessment_id=None):
    stmt = (
        select(Assessment, AssessmentVersion)
        .join(
            AssessmentVersion,
            (AssessmentVersion.assessment_id == Assessment.id)
            & (AssessmentVersion.version == Assessment.version),
        )
        .where(
            Assessment.is_published.is_(True),
            Assessment.is_diagnostic.is_(False),
            Assessment.assessment_type == AssessmentType.MIXED,
        )
    )
    if assessment_id:
        stmt = stmt.where(Assessment.id == assessment_id)
    rows = await db.execute(stmt.order_by(Assessment.updated_at.desc(), Assessment.id).limit(25))
    for assessment, version in rows:
        populated = [section for section in version.sections_snapshot if section.get("questions")]
        modalities = {
            "listening"
            if section.get("media_url") or any(q.get("media_url") for q in section["questions"])
            else "reading"
            for section in populated
        }
        if modalities == {"reading", "listening"} or (
            populated
            and set((version.cefr_calibration or {}).get("modalities", {}))
            == {"reading", "listening"}
        ):
            return assessment, version
    return None


async def assessment_quote(db, user, assessment_id, confirmation=None):
    assessment = await db.get(Assessment, assessment_id)
    if not assessment or not assessment.is_published:
        raise AppException("Simulation introuvable.", "ASSESSMENT_NOT_FOUND", 404)
    if assessment.is_diagnostic:
        decision = {
            "allowed": True,
            "unlimited": True,
            "remaining": None,
            "pack_remaining": 0,
            "referral_remaining": 0,
            "credit_cost": 0,
            "credit_balance": 0,
            "reset_at": None,
        }
    else:
        decision, _ = await component_decision(
            db, user, "comprehension", mixed=assessment.assessment_type == AssessmentType.MIXED
        )
    data = {
        "allowed": decision["allowed"],
        "lines": [
            {
                **quote_line("comprehension", decision),
                "duration_seconds": assessment.duration_seconds,
            }
        ],
        "deadline": None,
        "referral_cost": 0,
        "referral_balance": 0,
        "message": None if decision["allowed"] else "Aucun accès admissible pour cette simulation.",
    }
    content=[assessment.id,assessment.version,assessment.assessment_type.value,
        assessment.is_diagnostic,assessment.template_config,assessment.navigation_policy.value,
        assessment.scoring_policy.value,decision.get("period"),decision.get("unlimited_until"),
        decision.get("referral_redemption_id")]
    return {**data, **bind_quote(user.id,data,content,confirmation)}


async def production_requirements(db, user_id):
    levels = tuple(level.value for level in CEFRLevel)
    writing = await db.scalar(
        select(WritingCorrection.id)
        .join(WritingSubmission)
        .where(
            WritingSubmission.user_id == user_id,
            WritingCorrection.status.in_(
                [WritingCorrectionStatus.SUBMITTED, WritingCorrectionStatus.RETURNED]
            ),
            WritingCorrection.provider.in_(
                [CorrectionProviderType.AI, CorrectionProviderType.TEACHER]
            ),
            WritingCorrection.estimated_level.in_(levels),
        )
        .limit(1)
    )
    speaking = await db.scalar(
        select(SpeakingEvaluation.id)
        .where(
            SpeakingEvaluation.student_id == user_id,
            SpeakingEvaluation.evaluator_type.in_(
                [SpeakingEvaluatorType.AI, SpeakingEvaluatorType.TEACHER]
            ),
            SpeakingEvaluation.estimated_level.in_(levels),
        )
        .limit(1)
    )
    mixed_attempts = (
        await db.execute(
            select(Attempt.id, AssessmentVersion.sections_snapshot)
            .join(Assessment, Attempt.assessment_id == Assessment.id)
            .join(AssessmentVersion, Attempt.assessment_version_id == AssessmentVersion.id)
            .join(AttemptScore, AttemptScore.attempt_id == Attempt.id)
            .where(
                Attempt.user_id == user_id,
                Attempt.status == AttemptStatus.SUBMITTED,
                Assessment.assessment_type == AssessmentType.MIXED,
                Assessment.is_diagnostic.is_(False),
            )
            .order_by(Attempt.submitted_at.desc())
            .limit(15)
        )
    ).all()
    comprehension = False
    for attempt_id, snapshot in mixed_attempts:
        sections = [section for section in snapshot if section.get("questions")]
        modalities = {
            "listening"
            if section.get("media_url") or any(q.get("media_url") for q in section["questions"])
            else "reading"
            for section in sections
        }
        scored_modalities = await db.scalar(
            select(AttemptScore.modality_estimates).where(AttemptScore.attempt_id == attempt_id)
        )
        if modalities != {"reading", "listening"} and set(scored_modalities or {}) != {
            "reading",
            "listening",
        }:
            continue
        question_ids = {q["id"] for section in sections for q in section["questions"]}
        answered = await db.scalar(
            select(AttemptAnswer.id)
            .where(
                AttemptAnswer.attempt_id == attempt_id,
                AttemptAnswer.scoring_status.in_(
                    ("pending_evaluation", "invalid_response", "missing")
                ),
            )
            .limit(1)
        )
        submitted_ids = await db.scalars(
            select(AttemptAnswer.question_id).where(AttemptAnswer.attempt_id == attempt_id)
        )
        if (
            question_ids
            and not answered
            and question_ids <= {str(question_id) for question_id in submitted_ids}
        ):
            comprehension = True
            break
    return {
        "comprehension": comprehension,
        "writing": writing is not None,
        "speaking": speaking is not None,
    }


async def recommendation(db, user_id, coverage):
    requirements = await production_requirements(db, user_id)
    progress = {item["modality"]: item for item in coverage}
    practice_modality = next(
        (
            modality
            for modality in ("reading", "listening")
            if progress.get(modality, {}).get("trend") != "improving"
        ),
        None,
    )
    if all(requirements.values()):
        return {"kind": "full", "path": "/simulations/full", "requirements": requirements}
    if all(
        progress.get(modality, {}).get("trend") == "improving"
        for modality in ("reading", "listening")
    ):
        mock = await comprehension_mock(db)
        if mock and not requirements["comprehension"]:
            return {
                "kind": "comprehension",
                "path": f"/assessments/{mock[0].id}",
                "requirements": requirements,
            }
    return {
        "kind": "practice",
        "path": None,
        "requirements": requirements,
        "practice_modality": practice_modality,
    }


async def full_content(db, user_id=None):
    from app.modules.speaking.exam_service import (
        SECTION_A_DURATION_SECONDS,
        SECTION_B_DURATION_SECONDS,
    )

    mock = await comprehension_mock(db)
    a = await db.scalar(
        select(WritingTask)
        .where(
            WritingTask.is_published.is_(True), WritingTask.task_type == WritingTaskType.SECTION_A
        )
        .order_by(WritingTask.updated_at.desc(), WritingTask.id)
        .limit(1)
    )
    b = await db.scalar(
        select(WritingTask)
        .where(
            WritingTask.is_published.is_(True), WritingTask.task_type == WritingTaskType.SECTION_B
        )
        .order_by(WritingTask.updated_at.desc(), WritingTask.id)
        .limit(1)
    )
    from app.modules.speaking.studio import pair_for

    pair = await pair_for(db, user_id) if user_id else None
    if not pair:
        return None
    scenes = {}
    for section in ("section_a", "section_b"):
        scene = await db.scalar(
            select(SpeakingScenario)
            .where(SpeakingScenario.is_active.is_(True), SpeakingScenario.section == section)
            .where(SpeakingScenario.id == pair[1][section] if pair else True)
            .order_by(SpeakingScenario.updated_at.desc(), SpeakingScenario.id)
            .limit(1)
        )
        if scene:
            scenes[section] = (scene.id, scene.updated_at)
    if not (mock and a and b and len(scenes) == 2):
        return None
    return {
        "comprehension": (mock[0].id, mock[1].version, mock[1].id, mock[1].duration_seconds),
        "writing_a": (a.id, a.version, a.updated_at, a.duration_minutes * 60),
        "writing_b": (b.id, b.version, b.updated_at, b.duration_minutes * 60),
        "speaking": (None, None, scenes, SECTION_A_DURATION_SECONDS + SECTION_B_DURATION_SECONDS),
    }


async def covered_quote(db,user,content):
    quote=await full_quote(db,user)
    # The current practice exam inserts 60 seconds between speaking tasks.
    required=sum(part[3] for part in content.values())+60
    if quote["allowed"] and utc(quote["deadline"])<=dt.datetime.now(dt.UTC)+dt.timedelta(seconds=required):
        quote["allowed"]=False
    return quote


async def quote_full(db, user):
    content = await full_content(db, user.id)
    if not content:
        return {
            "allowed": False,
            "lines": [],
            "deadline": None,
            "referral_cost": 0,
            "referral_balance": 0,
            "message": "Les quatre épreuves publiées sont nécessaires.",
            "quote_key": None,
        }
    quote = await covered_quote(db,user,content)
    return {
        **quote,
        "lines": [
            {**line, "duration_seconds": content[line["component"]][3]} for line in quote["lines"]
        ],
        **bind_quote(user.id,quote,content),
        "message": None
        if quote["allowed"]
        else "Votre accès actuel ne couvre pas toutes les épreuves.",
    }


async def owned_run(db, user_id, run_id):
    run = await db.scalar(
        select(SimulationRun).where(SimulationRun.id == run_id, SimulationRun.user_id == user_id)
    )
    if not run:
        raise AppException("Simulation introuvable.", "SIMULATION_NOT_FOUND", 404)
    return run


async def active_run(db, user_id):
    return await db.scalar(
        select(SimulationRun)
        .where(
            SimulationRun.user_id == user_id,
            SimulationRun.closed_at.is_(None),
            SimulationRun.reservation_deadline > dt.datetime.now(dt.UTC),
        )
        .order_by(SimulationRun.created_at.desc())
        .limit(1)
    )


async def active_view(db, user_id):
    run = await active_run(db, user_id)
    if run:
        view = await view_run(db, run)
        if any(part["status"] in ("ready", "started", "pending") for part in view["components"]):
            return view
    return None


async def start_full(db, user, request_id, confirmed_quote):
    from app.modules.learning.journey_service import JourneyService
    from app.modules.speaking.exam_service import SpeakingExamService
    from app.modules.speaking.schemas import SpeakingExamCreate
    from app.modules.writing.service import WritingService

    await JourneyService.lock_user(db, user.id)
    existing = await db.scalar(
        select(SimulationRun).where(
            SimulationRun.user_id == user.id, SimulationRun.request_id == request_id
        )
    )
    digest=confirmation_id(confirmed_quote)
    if existing:
        if existing.confirmation_id and existing.confirmation_id!=digest:
            raise changed()
        return await view_run(db, existing)
    if await db.scalar(select(SimulationRun.id).where(SimulationRun.user_id==user.id,SimulationRun.confirmation_id==digest)):
        raise changed()
    if active := await active_view(db, user.id):
        return active
    content = await full_content(db, user.id)
    if not content:
        raise AppException(
            "Les quatre épreuves publiées sont nécessaires.", "SIMULATION_CONTENT_UNAVAILABLE", 409
        )
    quote = await covered_quote(db,user,content)
    bind_quote(user.id,quote,content,confirmed_quote)
    if not quote["allowed"]:
        raise AppException(
            "L’accès a changé. Vérifiez le nouveau devis.", "SIMULATION_QUOTE_CHANGED", 409
        )
    run = SimulationRun(
        user_id=user.id, request_id=request_id, confirmation_id=digest,reservation_deadline=quote["deadline"]
    )
    db.add(run)
    await db.flush()
    references = {component: str(uuid.uuid5(run.id, component)) for component in COMPONENT_FEATURE}
    references["speaking"] = "speaking:" + references["speaking"]
    allowed, lines, deadline = await reserve_components(
        db, user, references, bundle=bool(quote["referral_cost"])
    )
    if not allowed or lines != quote["lines"] or deadline != quote["deadline"]:
        raise AppException(
            "L’accès a changé. Vérifiez le nouveau devis.", "SIMULATION_QUOTE_CHANGED", 409
        )
    exam = await SpeakingExamService.create_exam(
        db,
        user.id,
        SpeakingExamCreate(request_key=references["speaking"].removeprefix("speaking:")),
        commit=False,
        scenario_ids={section: info[0] for section, info in content["speaking"][2].items()},
    )
    for kind, (content_id, version, _, _) in content.items():
        if kind in WRITING_COMPONENTS:
            task = await db.get(
                WritingTask, content_id, with_for_update=True, populate_existing=True
            )
            if task.version != version:
                raise AppException(
                    "Le sujet a changé. Vérifiez le nouveau devis.", "SIMULATION_QUOTE_CHANGED", 409
                )
            pinned = await WritingService.pin_task_version(db, task)
            content_id = pinned.id
        db.add(
            SimulationPart(
                simulation_id=run.id,
                kind=kind,
                content_id=content_id,
                content_version=version,
                usage_reference=references[kind],
                activity_id=exam.id if kind == "speaking" else None,
            )
        )
    await db.flush()
    return await view_run(db, run)


async def start_part(db, user, run_id, kind):
    from app.modules.assessments.service import AssessmentService
    from app.modules.learning.journey_service import JourneyService
    from app.modules.writing.service import WritingService

    await JourneyService.lock_user(db, user.id)
    run = await owned_run(db, user.id, run_id)
    part = await db.scalar(
        select(SimulationPart).where(
            SimulationPart.simulation_id == run.id, SimulationPart.kind == kind
        )
    )
    if part is None:
        raise AppException("Épreuve introuvable.", "SIMULATION_PART_NOT_FOUND", 404)
    if part.activity_id is None:
        if run.closed_at or utc(run.reservation_deadline) <= dt.datetime.now(dt.UTC):
            raise AppException("La réservation a expiré.", "SIMULATION_RESERVATION_EXPIRED", 409)
        if kind == "comprehension":
            activity = await AssessmentService.create_attempt(
                db,
                part.content_id,
                user_id=user.id,
                reservation_reference=part.usage_reference,
                expected_version=part.content_version,
            )
        else:
            pinned = await db.get(WritingTaskVersion, part.content_id)
            if pinned is None:
                raise AppException(
                    "Le sujet réservé est indisponible.", "SIMULATION_CONTENT_CHANGED", 409
                )
            existing = await db.scalar(
                select(WritingAttempt.id)
                .where(
                    WritingAttempt.user_id == user.id,
                    WritingAttempt.task_id == pinned.writing_task_id,
                    WritingAttempt.status == WritingAttemptStatus.DRAFT,
                    WritingAttempt.expires_at > dt.datetime.now(dt.UTC),
                )
                .limit(1)
            )
            if existing:
                raise AppException(
                    "Terminez la rédaction déjà en cours pour ce sujet.",
                    "SIMULATION_ATTEMPT_ACTIVE",
                    409,
                )
            activity = await WritingService.start_attempt(
                db, pinned.writing_task_id, user.id, pinned_version=pinned
            )
            usage = await db.scalar(
                select(LearningUsage).where(
                    LearningUsage.user_id == user.id,
                    LearningUsage.feature == "ai_writing",
                    LearningUsage.reference == part.usage_reference,
                    LearningUsage.status == "reserved",
                )
            )
            if not usage:
                raise AppException(
                    "La réservation de cette correction est indisponible.",
                    "SIMULATION_RESERVATION_UNAVAILABLE",
                    409,
                )
            usage.target_id = activity.id
        part.activity_id = activity.id
        await db.flush()
    return await view_run(db, run)


async def view_run(db, run):
    expired = bool(run.closed_at or utc(run.reservation_deadline) <= dt.datetime.now(dt.UTC))
    parts = (
        await db.scalars(select(SimulationPart).where(SimulationPart.simulation_id == run.id))
    ).all()
    components = []
    bands = {}
    band_dates = {}
    writing = []
    instant = dt.datetime.now(dt.UTC)
    for part in sorted(parts, key=lambda part: list(COMPONENT_FEATURE).index(part.kind)):
        path = None
        status = "expired" if expired else "ready"
        if part.activity_id and part.kind == "comprehension":
            attempt = await db.get(Attempt, part.activity_id)
            if attempt:
                submitted = attempt.status == AttemptStatus.SUBMITTED
                status = (
                    "graded"
                    if submitted
                    else "expired"
                    if utc(attempt.expires_at) <= instant
                    else "started"
                )
                path = f"/attempts/{attempt.id}" + (
                    "/results" if status in ("graded", "expired") else ""
                )
                if submitted:
                    score = await db.scalar(
                        select(AttemptScore).where(AttemptScore.attempt_id == attempt.id)
                    )
                    if score:
                        for modality, result in (score.modality_estimates or {}).items():
                            bands[modality] = result["band"]
                            band_dates[modality] = score.scored_at
        elif part.activity_id and part.kind == "speaking":
            exam = await db.get(SpeakingExam, part.activity_id)
            if exam:
                evaluation = await db.scalar(
                    select(SpeakingEvaluation).where(SpeakingEvaluation.exam_id == exam.id).limit(1)
                )
                status = (
                    "graded"
                    if evaluation
                    else "expired"
                    if exam.status in (SpeakingExamState.EXPIRED, SpeakingExamState.CANCELLED)
                    else "failed"
                    if exam.status == SpeakingExamState.FAILED
                    else "pending"
                    if exam.status
                    in (
                        SpeakingExamState.COMPLETED,
                        SpeakingExamState.EVALUATING,
                        SpeakingExamState.EVALUATED,
                    )
                    else "started"
                    if exam.started_at
                    else "expired"
                    if expired
                    else "ready"
                )
                path = (
                    f"/speaking/sessions/{exam.session_id}?simulation={run.id}"
                    if status != "expired" or exam.started_at
                    else None
                )
                if (
                    evaluation
                    and evaluation.estimated_level != "N/D"
                    and evaluation.evaluator_type != SpeakingEvaluatorType.MOCK
                ):
                    bands["speaking"] = evaluation.estimated_level
                    band_dates["speaking"] = evaluation.created_at
        elif part.activity_id:
            attempt = await db.get(WritingAttempt, part.activity_id)
            if attempt:
                status = (
                    "pending"
                    if attempt.status == WritingAttemptStatus.SUBMITTED
                    else "expired"
                    if expired or utc(attempt.expires_at) <= instant
                    else "started"
                )
                path = (
                    f"/writing/attempts/{attempt.id}/result"
                    if status == "pending"
                    else f"/writing/tasks/{attempt.task_id}?attempt={attempt.id}&simulation={run.id}"
                )
                correction = await db.scalar(
                    select(WritingCorrection)
                    .join(WritingSubmission)
                    .where(
                        WritingSubmission.attempt_id == attempt.id,
                        WritingCorrection.status.in_(
                            [WritingCorrectionStatus.SUBMITTED, WritingCorrectionStatus.RETURNED]
                        ),
                        WritingCorrection.provider != CorrectionProviderType.MOCK,
                    )
                )
                if correction:
                    status = "graded"
                    writing.append((correction.estimated_level, correction.updated_at))
                elif status == "pending":
                    job_status = await db.scalar(
                        select(ProductionFeedbackJob.status).where(
                            ProductionFeedbackJob.id == uuid.UUID(part.usage_reference)
                        )
                    )
                    if job_status == "failed" or (expired and job_status is None):
                        status = "failed"
        components.append(
            {"kind": part.kind, "label": LABELS[part.kind], "status": status, "path": path}
        )
    levels = [level.value for level in CEFRLevel]
    if len(writing) == 2 and all(band in levels for band, _ in writing):
        bands["writing"] = min((band for band, _ in writing), key=levels.index)
        band_dates["writing"] = max(date for _, date in writing)
    bands = {key: band for key, band in bands.items() if band in levels}
    return {
        "id": run.id,
        "deadline": run.reservation_deadline,
        "closed": expired,
        "components": components,
        "bands": bands,
        "band_details": {
            key: {
                "band": band,
                "source": "Simulation complète",
                "recorded_at": band_dates[key],
                "path": f"/simulations/full/{run.id}",
            }
            for key, band in bands.items()
        },
    }


async def writing_reservation(db, user_id, attempt_id):
    return await db.scalar(
        select(SimulationPart.usage_reference)
        .join(SimulationRun)
        .where(
            SimulationRun.user_id == user_id,
            SimulationPart.activity_id == attempt_id,
            SimulationPart.kind.in_(("writing_a", "writing_b")),
        )
    )


async def close_run(db, run):
    if run.closed_at:
        return
    parts = (
        await db.scalars(select(SimulationPart).where(SimulationPart.simulation_id == run.id))
    ).all()
    for part in parts:
        usage = await db.scalar(
            select(LearningUsage).where(
                LearningUsage.user_id == run.user_id,
                LearningUsage.reference == part.usage_reference,
                LearningUsage.feature.in_(("oral_practice_session", "ai_speaking"))
                if part.kind == "speaking"
                else LearningUsage.feature == COMPONENT_FEATURE[part.kind],
                LearningUsage.status == "reserved",
            )
        )
        if usage and not usage.target_id:
            await LearningAccess.release(db, run.user_id, usage.feature, usage.reference)
        elif usage and part.kind == "speaking":
            exam = await db.get(SpeakingExam, part.activity_id)
            if exam and not exam.started_at:
                await LearningAccess.release(db, run.user_id, usage.feature, usage.reference)
                exam.status = SpeakingExamState.CANCELLED
        elif usage and part.kind in WRITING_COMPONENTS and part.activity_id:
            job = await db.get(ProductionFeedbackJob, uuid.UUID(part.usage_reference))
            if not job or job.status == "failed":
                await LearningAccess.release(db, run.user_id, usage.feature, usage.reference)
    run.closed_at = dt.datetime.now(dt.UTC)
    await db.flush()


WRITING_COMPONENTS = ("writing_a", "writing_b")


async def release_expired_runs(db, limit=100):
    from app.modules.learning.journey_service import JourneyService

    now = dt.datetime.now(dt.UTC)
    rows = (
        await db.execute(
            select(SimulationRun.id, SimulationRun.user_id)
            .where(SimulationRun.closed_at.is_(None), SimulationRun.reservation_deadline <= now)
            .order_by(SimulationRun.reservation_deadline)
            .limit(limit)
        )
    ).all()
    for run_id, user_id in rows:
        await JourneyService.lock_user(db, user_id)
        run = await owned_run(db, user_id, run_id)
        if not run.closed_at:
            await close_run(db, run)
        await db.commit()
    return len(rows)


async def latest_bands(db, user_id):
    rows = await db.execute(
        select(Attempt, AttemptScore)
        .join(AttemptScore)
        .where(
            Attempt.user_id == user_id,
            Attempt.status == AttemptStatus.SUBMITTED,
            AttemptScore.modality_estimates.is_not(None),
        )
        .order_by(AttemptScore.scored_at.desc())
        .limit(40)
    )
    bands = {}
    for attempt, score in rows:
        for modality, result in (score.modality_estimates or {}).items():
            bands.setdefault(
                modality,
                {
                    "band": result["band"],
                    "source": "Simulation",
                    "recorded_at": score.scored_at,
                    "path": f"/attempts/{attempt.id}/results",
                },
            )
    runs = await db.scalars(
        select(SimulationRun)
        .where(SimulationRun.user_id == user_id)
        .order_by(SimulationRun.created_at.desc())
        .limit(12)
    )
    for run in runs:
        snapshot = await view_run(db, run)
        if set(snapshot["bands"]) == {"reading", "listening", "writing", "speaking"}:
            for modality, result in snapshot["band_details"].items():
                if modality in ("writing", "speaking"):
                    bands.setdefault(modality, result)
            break
    return bands
