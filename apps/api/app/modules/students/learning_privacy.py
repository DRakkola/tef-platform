"""Owned export and transactional erasure. Private files are retried after commit."""

import asyncio
import datetime as dt

import httpx
import structlog
from sqlalchemy import delete, select, update

from app.core.config import settings
from app.core.security import verify_password_timing_safe
from app.core.storage import get_storage
from app.modules.assessments.models import Attempt
from app.modules.auth.models import AuthRefreshSession
from app.modules.learning import journey_models as jm
from app.modules.learning import models as lm
from app.modules.learning import profile_models as pm
from app.modules.learning.readiness_models import ReadinessSnapshot
from app.modules.speaking.enums import SpeakingTurnSpeaker
from app.modules.speaking.models import (
    SpeakingEvaluation,
    SpeakingExam,
    SpeakingSection,
    SpeakingSession,
    SpeakingTurn,
)
from app.modules.writing.models import (
    WritingAttempt,
    WritingCorrection,
    WritingCorrectionItem,
    WritingSubmission,
)


async def authenticated(user, password):
    if user._password_hash:
        return verify_password_timing_safe(password, user._password_hash)
    if (
        not settings.SUPABASE_URL
        or not settings.SUPABASE_ANON_KEY
        or settings.ENVIRONMENT == "testing"
    ):
        return False
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            result = await client.post(
                settings.SUPABASE_URL.rstrip("/") + "/auth/v1/token?grant_type=password",
                headers={"apikey": settings.SUPABASE_ANON_KEY},
                json={"email": user.email, "password": password},
            )
            return result.status_code == 200 and result.json()["user"]["id"] == str(user.id)
    except httpx.HTTPError, ValueError, KeyError, TypeError:
        return False


def owned_turns(uid, *fields):
    return (
        select(*fields)
        .select_from(SpeakingTurn)
        .join(SpeakingSection, SpeakingSection.id == SpeakingTurn.section_id)
        .join(SpeakingExam, SpeakingExam.id == SpeakingSection.exam_id)
        .where(SpeakingExam.student_id == uid)
    )


async def erase(db, uid, now):
    keys = set(
        await db.scalars(
            select(WritingSubmission.storage_object_key).where(WritingSubmission.user_id == uid)
        )
    )
    keys.update(await db.scalars(owned_turns(uid, SpeakingTurn.audio_storage_key)))
    for key in keys:
        if key:
            db.add(pm.PendingErasure(object_key=key))
    await db.flush()
    await db.execute(
        update(AuthRefreshSession)
        .where(AuthRefreshSession.user_id == uid, AuthRefreshSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    for table in (
        pm.ProfileSnapshot,
        pm.Drill,
        pm.Difficulty,
        pm.Observation,
        jm.ReviewOutcome,
        jm.LearningPracticeSession,
        jm.StudyPlan,
        jm.LearningCompletion,
        jm.ProductionFeedbackJob,
        jm.SimulationRun,
        jm.WeeklyReminderDelivery,
        lm.SpacedReviewItem,
        lm.SkillAssessment,
        lm.StudentSkill,
        lm.Mistake,
        lm.StudentActivityEvent,
        lm.Recommendation,
        lm.ExerciseAttempt,
        WritingAttempt,
        Attempt,
    ):
        await db.execute(delete(table).where(table.user_id == uid))
    for model in (
        lm.SkillEvidence,
        ReadinessSnapshot,
        lm.ReadinessProfile,
        SpeakingEvaluation,
        SpeakingExam,
    ):
        await db.execute(delete(model).where(model.student_id == uid))
    await db.execute(
        delete(SpeakingSession).where(
            SpeakingSession.created_by_user_id == uid, SpeakingSession.booking_id.is_(None)
        )
    )


async def purge_files(db):
    rows = await db.scalars(
        select(pm.PendingErasure)
        .order_by(pm.PendingErasure.updated_at)
        .limit(100)
        .with_for_update(skip_locked=True)
    )
    for row in rows:
        try:
            if await asyncio.to_thread(get_storage().delete_file, row.object_key):
                await db.delete(row)
                continue
        except Exception:  # noqa: BLE001 - a failing storage adapter must leave the job queued
            structlog.get_logger().warning("learning_file_erasure_failed", job=str(row.id))
        row.updated_at = dt.datetime.now(dt.UTC)
    await db.commit()


async def export_page(db, uid, offset, limit):
    result = {}
    # Whitelist fields to avoid disclosing examiner instructions, storage keys or credentials.
    for table, owner, fields in [
        (pm.ProfileSnapshot, pm.ProfileSnapshot.user_id, "skills"),
        (
            pm.Observation,
            pm.Observation.user_id,
            "kind modality source_id section observed_at code data",
        ),
        (pm.Difficulty, pm.Difficulty.user_id, "code modality state next_review_at data"),
        (pm.Drill, pm.Drill.user_id, "modality code completed_at data outcome"),
        (
            lm.SkillEvidence,
            lm.SkillEvidence.student_id,
            "skill_id source_id source_type observed_at normalized_score confidence",
        ),
        (
            lm.StudentSkill,
            lm.StudentSkill.user_id,
            "skill_id mastery_score confidence last_assessed_at",
        ),
        (
            ReadinessSnapshot,
            ReadinessSnapshot.student_id,
            "generated_at estimated_level overall_estimate confidence",
        ),
        (WritingAttempt, WritingAttempt.user_id, "content submitted_at"),
        (
            SpeakingEvaluation,
            SpeakingEvaluation.student_id,
            "estimated_level session_id overall_score detailed_feedback strengths weaknesses recommendations",
        ),
    ]:
        stmt = (
            select(table.id, *(getattr(table, f) for f in fields.split()))
            .where(owner == uid)
            .order_by(table.id)
        )
        result[table.__tablename__] = [
            dict(row) for row in (await db.execute(stmt.offset(offset).limit(limit))).mappings()
        ]
    # Include saved learner-facing corrections, without provider transcripts,
    # voice plan instructions or examiner configuration.
    reports = await db.execute(
        select(SpeakingEvaluation.id, SpeakingEvaluation.evidence_snapshot)
        .where(SpeakingEvaluation.student_id == uid)
        .order_by(SpeakingEvaluation.id)
        .offset(offset)
        .limit(limit)
    )
    result["oral_reports"] = [
        {
            "evaluation_id": str(eid),
            "sections": [
                {
                    key: part[key]
                    for key in (
                        "section",
                        "level",
                        "ratings",
                        "summary",
                        "corrections",
                        "strengths",
                        "weaknesses",
                        "drills",
                    )
                    if key in part
                }
                for part in (snapshot or {}).get("sections", [])
            ],
        }
        for eid, snapshot in reports
    ]
    stmt = (
        select(
            WritingCorrectionItem.id,
            WritingCorrectionItem.original_text,
            WritingCorrectionItem.corrected_text,
            WritingCorrectionItem.explanation,
        )
        .join(WritingCorrection)
        .join(WritingSubmission)
        .where(WritingSubmission.user_id == uid)
        .order_by(WritingCorrectionItem.id)
    )
    result["writing_corrections"] = [
        dict(r) for r in (await db.execute(stmt.limit(limit).offset(offset))).mappings()
    ]
    q = (
        owned_turns(uid, SpeakingTurn, SpeakingExam.replay_until, SpeakingExam.session_id)
        .where(
            SpeakingTurn.speaker == SpeakingTurnSpeaker.CANDIDATE,
            SpeakingTurn.turn_metadata["privacy"].as_boolean().is_not(True),
        )
        .order_by(SpeakingTurn.id)
    )
    now = dt.datetime.now(dt.UTC)
    result["transcripts"] = []
    for turn, until, session in await db.execute(q.offset(offset).limit(limit)):
        if (turn.turn_metadata or {}).get("privacy"):
            continue
        clip = bool(
            turn.audio_storage_key
            and session
            and until
            and until.replace(tzinfo=dt.UTC) > now + dt.timedelta(seconds=62)
        )
        result["transcripts"].append(
            {
                "turn_id": str(turn.id),
                "text": turn.content_text,
                "replay_available": clip,
                "replay_path": f"/api/v1/speaking/sessions/{session}/clips/{turn.id}"
                if clip
                else None,
            }
        )
    return result
