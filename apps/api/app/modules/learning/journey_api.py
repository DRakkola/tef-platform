"""Authenticated student journey, practice, review and referral contracts."""

import datetime as dt
import re
import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.exceptions import AppException
from app.core.storage import StorageService, get_storage
from app.modules.auth.dependencies import require_role
from app.modules.billing.learning_access import ORAL_PRACTICE, LearningAccess
from app.modules.billing.learning_access_models import LearningReferralCode
from app.modules.billing.learning_referrals import (
    COOKIE,
    COOKIE_TTL,
    PENDING_COOKIE,
    ReferralService,
)
from app.modules.billing.referral_redemptions import redeem
from app.modules.learning import practice_catalog, simulations
from app.modules.learning.journey_models import LearningPracticeItem
from app.modules.learning.journey_schemas import (
    AccessDecision,
    CreditConfirmation,
    EvidencePage,
    FeedbackJobResponse,
    JourneyResponse,
    LearningPackages,
    PlanResponse,
    PracticeCatalogItem,
    PracticeCatalogPage,
    PracticeItem,
    PracticeSkillPage,
    QuickStart,
    QuickStatus,
    ReferralCapture,
    ReferralPage,
    ReferralRedemptionRequest,
    ReferralRedemptionResponse,
    ReviewPage,
    ReviewRequest,
    ScoreEstimate,
    SessionAnswer,
    SessionResponse,
    SessionStart,
    SessionTimeline,
    SimulationComponentKind,
    SimulationConfirmation,
    SimulationQuote,
    SimulationView,
    SpeakingScenarioView,
)
from app.modules.learning.journey_service import JourneyService
from app.modules.learning.models import Mistake, SkillEvidence, SpacedReviewItem
from app.modules.learning.practice_progress import comparable_trend
from app.modules.speaking.studio import practice_filter
from app.modules.users.models import User, UserRole

router = APIRouter(tags=["Student learning journey"])
student = require_role(UserRole.STUDENT, UserRole.ADMIN)
Page = Annotated[int, Query(ge=1, le=100000)]
Size = Annotated[int, Query(ge=1, le=100)]


@router.get("/students/me/journey", response_model=JourneyResponse)
async def journey(db: AsyncSession = Depends(get_db), user: User = Depends(student)):
    result = await JourneyService.journey(db, user)
    await db.commit()
    return result


@router.post("/students/me/daily-plan/adapt", response_model=PlanResponse)
async def adapt_plan(db: AsyncSession = Depends(get_db), user: User = Depends(student)):
    result = await JourneyService.plan(db, user, adapt=True)
    await db.commit()
    return result


@router.post("/practice-sessions", response_model=SessionResponse, status_code=201)
async def start_session(
    body: SessionStart, db: AsyncSession = Depends(get_db), user: User = Depends(student)
):
    result = await JourneyService.start_session(db, user, body)
    await db.commit()
    return result


@router.get("/practice/catalog", response_model=PracticeCatalogPage)
async def practice_library(
    page: Page = 1,
    page_size: Size = 20,
    q: Annotated[str, Query(max_length=120)] = "",
    modality: Literal["reading", "listening"] | None = None,
    level: Literal["A1", "A2", "B1", "B2", "C1", "C2"] | None = None,
    skill_id: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(student),
):
    return await practice_catalog.catalog(
        db, q=q, modality=modality, level=level, skill_id=skill_id, page=page, page_size=page_size
    )


@router.get("/practice/recommendations", response_model=list[PracticeCatalogItem])
async def recommended_practice(db: AsyncSession = Depends(get_db), user: User = Depends(student)):
    return await practice_catalog.recommended(db, user.id)


@router.get("/practice/catalog/skills", response_model=PracticeSkillPage)
async def practice_skills(
    page: Page = 1,
    page_size: Size = 20,
    q: Annotated[str, Query(max_length=120)] = "",
    modality: Literal["reading", "listening"] | None = None,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(student),
):
    return await practice_catalog.catalog_skills(
        db, q=q, modality=modality, page=page, page_size=page_size
    )


@router.get("/practice-sessions/quick", response_model=QuickStatus | None)
async def active_quick(db: AsyncSession = Depends(get_db), user: User = Depends(student)):
    active = await JourneyService.active_quick_round(db, user.id)
    if not active:
        return None
    total, answered = (
        await db.execute(
            select(func.count(), func.count(LearningPracticeItem.attempt_id)).where(
                LearningPracticeItem.session_id == active.id
            )
        )
    ).one()
    return {"answered_count": answered, "total_questions": total}


@router.post("/practice-sessions/quick", response_model=SessionResponse, status_code=201)
async def launch_quick(
    body: QuickStart, db: AsyncSession = Depends(get_db), user: User = Depends(student)
):
    result = await JourneyService.start_session(
        db, user, SessionStart(request_key=body.request_key, count=3), quick=True
    )
    await db.commit()
    return result


@router.post("/simulations/quote", response_model=SimulationQuote)
@router.get("/students/me/simulations/full/quote", response_model=SimulationQuote)
async def full_simulation_quote(db: AsyncSession = Depends(get_db), user: User = Depends(student)):
    return await simulations.quote_full(db, user)


@router.get("/exam-sessions/me/active", response_model=SimulationView | None)
@router.get("/students/me/simulations/full/active", response_model=SimulationView | None)
async def active_full_simulation(db: AsyncSession = Depends(get_db), user: User = Depends(student)):
    return await simulations.active_view(db, user.id)


@router.post("/simulations/start", response_model=SimulationView, status_code=201)
@router.post("/students/me/simulations/full", response_model=SimulationView, status_code=201)
async def reserve_full_simulation(
    body: SimulationConfirmation, db: AsyncSession = Depends(get_db), user: User = Depends(student)
):
    return await simulations.start_full(db, user, body.request_id, body.quote_key)


@router.post("/exam-sessions/{run_id}/sync", response_model=SimulationView)
@router.get("/exam-sessions/{run_id}/state", response_model=SimulationView)
@router.get("/students/me/simulations/full/{run_id}", response_model=SimulationView)
async def get_full_simulation(
    run_id: uuid.UUID, db: AsyncSession = Depends(get_db), user: User = Depends(student)
):
    return await simulations.view_run(db, await simulations.owned_run(db, user.id, run_id))


@router.post("/students/me/simulations/full/{run_id}/parts/{kind}", response_model=SimulationView)
async def start_full_simulation_part(
    run_id: uuid.UUID,
    kind: SimulationComponentKind,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(student),
):
    return await simulations.start_part(db, user, run_id, kind)


@router.post("/exam-sessions/{run_id}/parts/{kind}/submit", response_model=SimulationView)
async def submit_simulation_part(
    run_id: uuid.UUID,
    kind: Literal["comprehension", "writing_a", "writing_b", "EO_A", "EO_B"],
    db: AsyncSession = Depends(get_db),
    user: User = Depends(student),
    storage: StorageService = Depends(get_storage),
):
    return await simulations.submit_part(db, user, run_id, kind, storage)


@router.get("/exam-sessions/{run_id}/timeline", response_model=SessionTimeline)
async def session_timeline(
    run_id: uuid.UUID,
    page: Page = 1,
    page_size: Size = 20,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(student),
):
    run = await simulations.owned_run(db, user.id, run_id)
    await simulations.view_run(db, run)
    entries = sorted(
        (run.timing_snapshot or {}).get("timeline", {}).items(),
        key=lambda pair: dt.datetime.fromisoformat(pair[1]),
    )
    return {
        "items": [
            {"key": k, "at": v} for k, v in entries[(page - 1) * page_size : page * page_size]
        ],
        "total": len(entries),
        "page": page,
        "page_size": page_size,
    }


@router.post("/exam-sessions/{run_id}/close", response_model=SimulationView)
@router.post("/students/me/simulations/full/{run_id}/close", response_model=SimulationView)
async def close_full_simulation(
    run_id: uuid.UUID, db: AsyncSession = Depends(get_db), user: User = Depends(student)
):
    await JourneyService.lock_user(db, user.id)
    run = await simulations.owned_run(db, user.id, run_id)
    if not run.closed_at:
        await simulations.close_run(db, run)
    return await simulations.view_run(db, run)


@router.get("/practice-sessions/{session_id}", response_model=SessionResponse)
async def get_session(
    session_id: uuid.UUID, db: AsyncSession = Depends(get_db), user: User = Depends(student)
):
    return await JourneyService.session(db, user.id, session_id)


@router.post("/practice-sessions/{session_id}/answers", response_model=SessionResponse)
async def answer_session(
    session_id: uuid.UUID,
    body: SessionAnswer,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(student),
):
    result = await JourneyService.answer(db, user, session_id, body)
    await db.commit()
    return result


@router.get("/students/me/reviews", response_model=ReviewPage)
async def reviews(
    page: Page = 1,
    page_size: Size = 20,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(student),
):
    base = select(SpacedReviewItem).where(
        SpacedReviewItem.user_id == user.id, SpacedReviewItem.entity_type != "concept"
    )
    total = await db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = (
        await db.scalars(
            base.order_by(SpacedReviewItem.next_review_at)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    items = []
    for row in rows:
        mistake = await db.scalar(
            select(Mistake)
            .where(
                Mistake.user_id == user.id,
                (Mistake.exercise_id == row.entity_id)
                if row.entity_type == "exercise"
                else (Mistake.question_id == row.entity_id),
            )
            .order_by(Mistake.last_occurred_at.desc())
            .limit(1)
        )
        _, practice_path = await JourneyService.review_context(db, row)
        items.append(
            {
                "id": row.id,
                "skill_id": row.skill_id,
                "entity_id": row.entity_id,
                "entity_type": row.entity_type,
                "next_review_at": row.next_review_at,
                "interval_days": row.review_interval_days,
                "explanation": mistake.explanation if mistake else None,
                "user_answer": mistake.user_answer if mistake else None,
                "correct_answer": mistake.correct_answer if mistake else None,
                "practice_path": practice_path,
            }
        )
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.post("/students/me/reviews/{review_id}/outcomes", status_code=204)
async def review_outcome(
    review_id: uuid.UUID,
    body: ReviewRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(student),
):
    await JourneyService.review(db, user, review_id, body)
    await db.commit()


@router.get("/students/me/evidence", response_model=EvidencePage)
async def evidence(
    page: Page = 1,
    page_size: Size = 20,
    modality: Literal["reading", "listening", "writing", "speaking"] | None = None,
    skill_id: uuid.UUID | None = None,
    range: Literal["7d", "30d", "90d", "all"] = "all",
    db: AsyncSession = Depends(get_db),
    user: User = Depends(student),
):
    base = select(SkillEvidence).where(SkillEvidence.student_id == user.id)
    if range != "all":
        base = base.where(
            SkillEvidence.observed_at
            >= dt.datetime.now(dt.UTC) - dt.timedelta(days=int(range[:-1]))
        )
    if skill_id:
        base = base.where(SkillEvidence.skill_id == skill_id)
    if modality:
        base = base.where(SkillEvidence.metadata_payload["modality"].as_string() == modality)
    total = await db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = (
        await db.scalars(
            base.order_by(SkillEvidence.observed_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    return {
        "items": [
            {
                "id": str(row.id),
                "skill_id": str(row.skill_id),
                "skill_name": (row.metadata_payload or {}).get("skill_name", ""),
                "modality": (row.metadata_payload or {}).get("modality"),
                "source_type": row.source_type,
                "activity_path": (
                    f"/practice/attempts/{row.source_id}"
                    if row.source_type == "exercise"
                    else f"/attempts/{row.metadata_payload['attempt_id']}/results"
                    if (row.metadata_payload or {}).get("attempt_id")
                    else f"/writing/{row.metadata_payload['submission_id']}/result"
                    if (row.metadata_payload or {}).get("submission_id")
                    else f"/speaking/sessions/{row.metadata_payload['session_id']}"
                    if (row.metadata_payload or {}).get("session_id")
                    else None
                ),
                "normalized_score": row.normalized_score,
                "confidence": row.confidence,
                "observed_at": row.observed_at.isoformat(),
                "calculation_version": row.calculation_version,
                "taxonomy_version_id": str(row.taxonomy_version_id)
                if row.taxonomy_version_id
                else None,
            }
            for row in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
        "comparison": comparable_trend(
            (await db.scalars(base.order_by(SkillEvidence.observed_at.desc()).limit(5000))).all(),
            require_verified=settings.LEARNING_PROFILE_MODE == "active",
        )
        if skill_id or range != "all"
        else None,
    }


@router.get("/students/me/allowances", response_model=list[AccessDecision])
async def allowances(db: AsyncSession = Depends(get_db), user: User = Depends(student)):
    result = await LearningAccess.allowances(db, user)
    await db.commit()
    return result


@router.get("/students/me/access/{feature}", response_model=AccessDecision)
async def access(
    feature: Literal["exercises", "mock_tests", "ai_writing", "ai_speaking", "ai_oral_practice"],
    db: AsyncSession = Depends(get_db),
    user: User = Depends(student),
):
    canonical = (
        "ai_speaking"
        if feature == ORAL_PRACTICE and not await LearningAccess.uses_oral_minutes(db, user)
        else feature
    )
    result = await LearningAccess.decision(
        db, user, canonical, allow_referral=feature != ORAL_PRACTICE
    )
    await db.commit()
    return result


@router.post("/referrals/capture", status_code=204)
async def capture_referral(
    body: ReferralCapture, request: Request, response: Response, db: AsyncSession = Depends(get_db)
):
    await set_referral_cookies(body.code, request, response, db)


async def set_referral_cookies(
    code_value: str, request: Request, response: Response, db: AsyncSession
) -> None:
    if not ReferralService.enabled():
        return
    code = await db.scalar(
        select(LearningReferralCode).where(LearningReferralCode.code == code_value)
    )
    if not code:
        return
    response.set_cookie(
        COOKIE,
        ReferralService.token(code.code, request.cookies.get(COOKIE)),
        max_age=COOKIE_TTL,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
    )
    response.set_cookie(
        PENDING_COOKIE, "1", max_age=COOKIE_TTL, secure=settings.cookie_secure, samesite="lax"
    )


@router.get("/referrals/r/{code}", include_in_schema=False)
async def referral_link(code: str, request: Request, db: AsyncSession = Depends(get_db)):
    response = RedirectResponse("/register", status_code=303, headers={"Cache-Control": "no-store"})
    if re.fullmatch(r"[A-Za-z0-9_-]{8,40}", code):
        await set_referral_cookies(code, request, response, db)
    return response


@router.get("/students/me/referrals", response_model=ReferralPage)
async def referral_status(
    page: Page = 1,
    page_size: Size = 20,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(student),
):
    result = await ReferralService.status(db, user, page, page_size)
    await db.commit()
    return result


@router.post(
    "/students/me/referrals/redeem", response_model=ReferralRedemptionResponse, status_code=201
)
async def redeem_referral_credits(
    body: ReferralRedemptionRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role(UserRole.STUDENT)),
):
    result = await redeem(db, user.id, body.feature, body.request_id)
    await db.commit()
    return result


@router.get(
    "/writing/submissions/{submission_id}/automated-feedback/access",
    response_model=AccessDecision,
)
async def writing_feedback_access(
    submission_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(student),
):
    from app.modules.learning.production_feedback import FeedbackService

    decision, _, _ = await FeedbackService.writing_access(db, user, submission_id)
    return decision


@router.post(
    "/writing/submissions/{submission_id}/automated-feedback",
    response_model=FeedbackJobResponse,
    status_code=202,
)
async def request_writing_feedback(
    submission_id: uuid.UUID,
    body: CreditConfirmation,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(student),
):
    from app.modules.learning.production_feedback import FeedbackService

    result = await FeedbackService.request_writing(db, user, submission_id, body.confirmed)
    await db.commit()
    return result


@router.get("/students/me/feedback-jobs/{job_id}", response_model=FeedbackJobResponse)
async def feedback_job(
    job_id: uuid.UUID, db: AsyncSession = Depends(get_db), user: User = Depends(student)
):
    from app.modules.learning.journey_models import ProductionFeedbackJob
    from app.modules.learning.production_feedback import FeedbackService

    job = await db.scalar(
        select(ProductionFeedbackJob).where(
            ProductionFeedbackJob.id == job_id, ProductionFeedbackJob.user_id == user.id
        )
    )
    if not job:
        raise AppException("Correction introuvable.", "FEEDBACK_JOB_NOT_FOUND", 404)
    return FeedbackService.response(job)


@router.get(
    "/writing/submissions/{submission_id}/automated-feedback",
    response_model=FeedbackJobResponse | None,
)
async def submission_feedback_job(
    submission_id: uuid.UUID, db: AsyncSession = Depends(get_db), user: User = Depends(student)
):
    from app.modules.learning.journey_models import ProductionFeedbackJob
    from app.modules.learning.production_feedback import FeedbackService
    from app.modules.writing.models import WritingSubmission

    submission = await db.scalar(
        select(WritingSubmission.id).where(
            WritingSubmission.id == submission_id, WritingSubmission.user_id == user.id
        )
    )
    if not submission:
        raise AppException("Copie introuvable.", "SUBMISSION_NOT_FOUND", 404)
    job = await db.scalar(
        select(ProductionFeedbackJob).where(
            ProductionFeedbackJob.user_id == user.id,
            ProductionFeedbackJob.feature == "ai_writing",
            ProductionFeedbackJob.entity_id == submission_id,
        )
    )
    return FeedbackService.response(job) if job else None


@router.post("/students/me/daily-plan/tasks/{task_id}/{action}", response_model=PlanResponse)
async def adjust_task(
    task_id: uuid.UUID,
    action: Literal["dismiss", "replace"],
    db: AsyncSession = Depends(get_db),
    user: User = Depends(student),
):
    from app.modules.learning.journey_models import StudyPlan, StudyTask
    from app.modules.learning.models import Exercise

    await JourneyService.lock_user(db, user.id)
    task = await db.scalar(
        select(StudyTask)
        .join(StudyPlan)
        .where(StudyTask.id == task_id, StudyPlan.user_id == user.id)
    )
    if not task:
        raise AppException("Activité introuvable.", "TASK_NOT_FOUND", 404)
    if task.status != "pending":
        raise AppException(
            "Cette activité a déjà commencé ou a été ajustée.", "TASK_ALREADY_STARTED", 409
        )
    replacement = None
    if action == "replace":
        if task.entity_type != "exercise":
            raise AppException(
                "Cette activité ne peut pas être remplacée par un exercice.",
                "NO_TASK_ALTERNATIVE",
                409,
            )
        used = select(StudyTask.entity_id).where(StudyTask.plan_id == task.plan_id)
        replacement = await db.scalar(
            select(Exercise)
            .where(
                Exercise.is_published.is_(True),
                Exercise.domain == task.modality,
                Exercise.response_type == "single_choice",
                Exercise.id.not_in(used),
            )
            .order_by(Exercise.difficulty, Exercise.id)
            .limit(1)
        )
        if replacement is None:
            raise AppException(
                "Aucune autre activité publiée n’est disponible pour le moment.",
                "NO_TASK_ALTERNATIVE",
                404,
            )
    task.status = "dismissed" if action == "dismiss" else "replaced"
    task.replacement_reason = "Choix de l’étudiant."
    if replacement:
        db.add(
            StudyTask(
                plan_id=task.plan_id,
                entity_type="exercise",
                entity_id=replacement.id,
                title=replacement.title,
                reason="Une autre activité sur la même modalité.",
                modality=task.modality,
                minutes=task.minutes,
                position=task.position,
            )
        )
    await db.flush()
    result = await JourneyService.plan(db, user)
    await db.commit()
    return result


@router.get("/students/me/speaking-scenarios/{scenario_id}", response_model=SpeakingScenarioView)
async def speaking_scenario(
    scenario_id: uuid.UUID, db: AsyncSession = Depends(get_db), user: User = Depends(student)
):
    from app.modules.admin.speaking_scenario_models import SpeakingScenario

    row = await db.scalar(
        select(SpeakingScenario).where(
            SpeakingScenario.id == scenario_id, await practice_filter(db)
        )
    )
    if not row:
        raise AppException("Scénario indisponible.", "SCENARIO_NOT_FOUND", 404)
    return {
        "id": row.id,
        "title": row.title,
        "target_level": row.target_level,
        "document_title": row.document_title,
        "document_content": row.document_content,
    }


@router.get("/writing/submissions/{submission_id}/feedback-history", response_model=EvidencePage)
async def writing_feedback_history(
    submission_id: uuid.UUID,
    page: Page = 1,
    page_size: Size = 20,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(student),
):
    from app.modules.admin.models import AuditEvent
    from app.modules.writing.models import WritingSubmission

    if not await db.scalar(
        select(WritingSubmission.id).where(
            WritingSubmission.id == submission_id, WritingSubmission.user_id == user.id
        )
    ):
        raise AppException("Copie introuvable.", "SUBMISSION_NOT_FOUND", 404)
    base = select(AuditEvent).where(
        AuditEvent.entity_type == "writing_submission",
        AuditEvent.entity_id == submission_id,
        AuditEvent.action.in_(
            [
                "writing_correction_superseded",
                "teacher_feedback_returned",
                "automated_feedback_returned",
            ]
        ),
    )
    total = await db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = (
        await db.scalars(
            base.order_by(AuditEvent.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    return {
        "items": [
            {
                "id": str(row.id),
                "action": row.action,
                "created_at": row.created_at.isoformat(),
                **{
                    key: (row.payload or {}).get(key)
                    for key in (
                        "provider",
                        "score",
                        "estimated_level",
                        "reviewer_id",
                        "model",
                        "rubric_version",
                    )
                },
            }
            for row in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.post(
    "/speaking/sessions/{session_id}/automated-feedback",
    response_model=FeedbackJobResponse,
    status_code=202,
)
async def request_oral_feedback(
    session_id: uuid.UUID,
    body: CreditConfirmation,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(student),
):
    from app.modules.learning.production_feedback import FeedbackService

    result = await FeedbackService.request_speaking(db, user, session_id, body.confirmed)
    await db.commit()
    return result


@router.get(
    "/speaking/sessions/{session_id}/automated-feedback/access", response_model=AccessDecision
)
async def oral_feedback_access(
    session_id: uuid.UUID, db: AsyncSession = Depends(get_db), user: User = Depends(student)
):
    from app.modules.learning.production_feedback import FeedbackService

    result = await FeedbackService.speaking_access(db, user, session_id)
    await db.commit()
    return result


@router.get(
    "/speaking/sessions/{session_id}/automated-feedback", response_model=FeedbackJobResponse | None
)
async def oral_feedback(
    session_id: uuid.UUID, db: AsyncSession = Depends(get_db), user: User = Depends(student)
):
    from app.modules.learning.journey_models import ProductionFeedbackJob
    from app.modules.learning.production_feedback import FeedbackService
    from app.modules.speaking.service import SpeakingService

    await SpeakingService.get_session_by_id(db, session_id, user)
    job = await db.scalar(
        select(ProductionFeedbackJob).where(
            ProductionFeedbackJob.user_id == user.id,
            ProductionFeedbackJob.feature == "ai_speaking",
            ProductionFeedbackJob.entity_id == session_id,
        )
    )
    return FeedbackService.response(job) if job else None


@router.get("/students/me/score-simulator", response_model=ScoreEstimate)
async def simulate_score(
    score: Annotated[int, Query(ge=0, le=100)],
    db: AsyncSession = Depends(get_db),
    user: User = Depends(student),
):
    from app.modules.billing.learning_catalog import VIP_PLAN_SKU
    from app.modules.learning.assessment_mapping import default_mapping_provider

    membership = await LearningAccess.membership(db, user.id)
    if user.role != UserRole.ADMIN and (not membership or membership.product.sku != VIP_PLAN_SKU):
        raise AppException("Le simulateur est inclus dans VIP Examen.", "VIP_REQUIRED", 403)
    return default_mapping_provider.map_score_to_estimate(score)


@router.get("/learning/packages", response_model=LearningPackages)
async def learning_packages(db: AsyncSession = Depends(get_db)):
    from app.modules.billing.enums import BillingInterval
    from app.modules.billing.learning_catalog import (
        EUR_MONTHLY,
        LEARNING_PLAN_SKUS,
        PREP_SKUS,
        TND_MONTHLY,
        learning_ai_available,
        learning_stripe_price_id,
        stripe_available,
    )
    from app.modules.billing.models import Product, ProductPrice

    rows = await db.execute(
        select(
            Product.sku, ProductPrice.id, ProductPrice.amount_cents, ProductPrice.provider_price_id
        )
        .join(ProductPrice)
        .where(
            Product.sku.in_((*LEARNING_PLAN_SKUS, *PREP_SKUS)),
            Product.is_active.is_(True),
            ProductPrice.is_active.is_(True),
            ProductPrice.billing_interval == BillingInterval.MONTHLY,
            ProductPrice.currency == "EUR",
        )
        .order_by(ProductPrice.created_at.desc(), ProductPrice.id)
    )
    configured: dict[str, tuple[uuid.UUID, int, str | None]] = {}
    for sku, price_id, amount, provider_price_id in rows:
        configured.setdefault(sku, (price_id, amount, provider_price_id))
    enabled = settings.LEARNING_PAID_PACKAGES_ENABLED and learning_ai_available()
    prices = []
    for sku, name in zip(LEARNING_PLAN_SKUS, ("Essentiel", "Intensif", "VIP Examen"), strict=True):
        price_id, amount, provider_price_id = configured.get(sku, (None, EUR_MONTHLY[sku], None))
        prices.append(
            {
                "sku": sku,
                "name": name,
                "eur_cents": amount,
                "tnd_monthly": TND_MONTHLY[sku],
                "checkout_price_id": price_id
                if enabled
                and stripe_available()
                and learning_stripe_price_id(sku, provider_price_id)
                else None,
            }
        )
    return {
        "plans": prices,
        "benefits_available": settings.LEARNING_PAID_PACKAGES_ENABLED,
        "paid_packages_available": bool(enabled and configured),
        "referrals_available": ReferralService.enabled(),
    }


@router.get("/practice-attempts/{attempt_id}", response_model=PracticeItem)
async def saved_practice(
    attempt_id: uuid.UUID, db: AsyncSession = Depends(get_db), user: User = Depends(student)
):
    from sqlalchemy.orm import selectinload

    from app.modules.learning.models import ExerciseAttempt
    from app.modules.learning.service import LearningService

    attempt = await db.scalar(
        select(ExerciseAttempt)
        .where(ExerciseAttempt.id == attempt_id, ExerciseAttempt.user_id == user.id)
        .options(selectinload(ExerciseAttempt.exercise_version))
    )
    if not attempt:
        raise AppException("Résultat introuvable.", "EXERCISE_ATTEMPT_NOT_FOUND", 404)
    version = attempt.exercise_version
    question: dict[str, Any] = {
        "title": version.title if version else "Exercice historique",
        "prompt": version.prompt if version else "Le document d’origine n’est plus disponible.",
        "instructions": version.instructions if version else None,
        "passage_text": version.passage_text if version else None,
        "media_url": version.media_url if version else None,
        "modality": version.domain if version else "reading",
        "level": version.level if version else "Non précisé",
        "points": version.points if version else attempt.points_awarded,
        "skills": [],
        "options": [],
    }
    return {
        "id": attempt.id,
        "exercise_id": attempt.exercise_id,
        "position": 0,
        "answered": True,
        "question": question,
        "result": LearningService._format_exercise_attempt_result(attempt),
    }
