"""Durable production-feedback jobs; worker failures restore reserved access."""

import uuid

from sqlalchemy import select

from app.core.config import settings
from app.core.exceptions import AppException
from app.core.metrics import metrics
from app.modules.billing.learning_access import LearningAccess
from app.modules.billing.learning_access_models import LearningUsage
from app.modules.learning.journey_models import ProductionFeedbackJob
from app.modules.learning.journey_service import JourneyService
from app.modules.writing.enums import WritingSubmissionStatus, WritingTaskType
from app.modules.writing.models import WritingCorrection, WritingSubmission, WritingTask


class FeedbackService:
    @staticmethod
    async def writing_access(db, user, submission_id):
        scope = await db.scalar(
            select(WritingTask.task_type)
            .join(WritingSubmission, WritingSubmission.task_id == WritingTask.id)
            .where(WritingSubmission.id == submission_id, WritingSubmission.user_id == user.id)
        )
        if scope is None:
            raise AppException("Copie introuvable.", "SUBMISSION_NOT_FOUND", 404)
        decision = await LearningAccess.decision(db, user, "ai_writing", referral_scope=scope)
        from app.modules.learning.simulations import writing_reservation

        attempt_id = await db.scalar(
            select(WritingSubmission.attempt_id).where(WritingSubmission.id == submission_id)
        )
        reference = await writing_reservation(db, user.id, attempt_id)
        if reference:
            usage = await db.scalar(
                select(LearningUsage).where(
                    LearningUsage.user_id == user.id,
                    LearningUsage.feature == "ai_writing",
                    LearningUsage.reference == reference,
                    LearningUsage.status == "reserved",
                )
            )
            decision.update(
                allowed=bool(usage) and decision["enabled"],
                credit_cost=0,
                requires_confirmation=False,
                covered_by_session=bool(usage),
            )
            return decision, scope, False
        section_a_only = (
            decision["included_scope"] == "section_a"
            and decision["remaining"]
            and scope != WritingTaskType.SECTION_A
        )
        if section_a_only:
            decision["remaining"] = 0
            decision["allowed"] = decision["enabled"] and decision["referral_remaining"] > 0
        return decision, scope, bool(section_a_only)

    @staticmethod
    def response(job):
        return {
            "id": job.id,
            "feature": job.feature,
            "entity_id": job.entity_id,
            "status": job.status,
            "error_code": job.error_code,
            "result_id": job.result_id,
            "updated_at": job.updated_at,
        }

    @classmethod
    async def request_writing(cls, db, user, submission_id, confirmed=False):
        await JourneyService.lock_user(db, user.id)
        submission = await db.scalar(
            select(WritingSubmission)
            .where(WritingSubmission.id == submission_id, WritingSubmission.user_id == user.id)
            .with_for_update()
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
        if job and job.status in ("queued", "processing", "completed"):
            return cls.response(job)
        existing_result = await db.scalar(
            select(WritingCorrection.id).where(WritingCorrection.submission_id == submission_id)
        )
        if existing_result and job:
            job.status = "completed"
            job.result_id = existing_result
            job.error_code = None
            await db.flush()
            return cls.response(job)
        if existing_result:
            raise AppException(
                "Cette copie dispose déjà d’une correction.", "CORRECTION_ALREADY_AVAILABLE", 409
            )
        if submission.assigned_teacher_id is not None:
            raise AppException(
                "Une correction par enseignant est déjà en cours.",
                "TEACHER_REVIEW_IN_PROGRESS",
                409,
            )
        if not settings.GEMINI_API_KEY or not settings.AI_WRITING_ENABLED:
            raise AppException(
                "La correction automatique est indisponible. Votre texte reste sauvegardé.",
                "AI_PROVIDER_NOT_CONFIGURED",
                503,
            )
        decision, scope, referral_only = await cls.writing_access(db, user, submission_id)
        if referral_only and not decision["allowed"]:
            raise AppException(
                "La correction incluse avec Gratuit couvre la Section A.",
                "FREE_WRITING_SECTION_REQUIRED",
                402,
            )
        from app.modules.learning.simulations import writing_reservation

        reservation = await writing_reservation(db, user.id, submission.attempt_id)
        if reservation and not decision["allowed"]:
            raise AppException(
                "La réservation de cette correction a expiré.",
                "SIMULATION_RESERVATION_EXPIRED",
                409,
            )
        if job is None:
            job = ProductionFeedbackJob(
                user_id=user.id, feature="ai_writing", entity_id=submission_id
            )
            if reservation:
                job.id = uuid.UUID(reservation)
            db.add(job)
            await db.flush()
        usage = await LearningAccess.consume(
            db,
            user,
            "ai_writing",
            str(job.id),
            confirmed=confirmed,
            reserve=True,
            referral_only=referral_only,
            referral_scope=scope,
        )
        if reservation:
            usage.target_id = submission_id
        job.status = "queued"
        job.error_code = None
        submission.status = WritingSubmissionStatus.QUEUED
        await db.flush()
        return cls.response(job)

    @staticmethod
    async def process(db, job, storage, provider=None):
        from app.modules.writing.providers.ai import AICorrectionProvider
        from app.modules.writing.service import WritingService

        if job.feature == "ai_speaking":
            from uuid import UUID

            from app.modules.speaking.models import SpeakingExam
            from app.workers.tasks import evaluate_speaking_exam_core

            exam = await db.scalar(
                select(SpeakingExam).where(
                    SpeakingExam.session_id == job.entity_id, SpeakingExam.student_id == job.user_id
                )
            )
            if not exam:
                raise AppException(
                    "Aucune transcription persistante n’est disponible.",
                    "SPEAKING_FEEDBACK_UNAVAILABLE",
                    503,
                )
            result = await evaluate_speaking_exam_core(db, exam.id)
            await db.refresh(job)
            if result.get("status") not in ("success", "already_evaluated"):
                raise AppException("L’évaluation a échoué.", "SPEAKING_FEEDBACK_UNAVAILABLE", 503)
            job.status = "completed"
            job.result_id = UUID(result["evaluation_id"])
            usage = await db.scalar(
                select(LearningUsage).where(
                    LearningUsage.user_id == job.user_id,
                    LearningUsage.feature == "ai_speaking",
                    LearningUsage.target_id == job.entity_id,
                )
            )
            if usage:
                usage.status = "consumed"
            await db.flush()
            return
        correction = await WritingService.process_mock_correction(
            db, job.entity_id, storage, provider_override=provider or AICorrectionProvider()
        )
        job.status = "completed"
        job.result_id = correction.id
        usage = await db.scalar(
            select(LearningUsage).where(
                LearningUsage.user_id == job.user_id,
                LearningUsage.feature == job.feature,
                LearningUsage.reference == str(job.id),
            )
        )
        if usage:
            usage.status = "consumed"
        await db.flush()

    @staticmethod
    async def fail(db, job):
        reference = str(job.id)
        if job.feature == "ai_speaking":
            usage = await db.scalar(
                select(LearningUsage).where(
                    LearningUsage.user_id == job.user_id,
                    LearningUsage.feature == job.feature,
                    LearningUsage.target_id == job.entity_id,
                )
            )
            if usage:
                reference = usage.reference
        await LearningAccess.release(db, job.user_id, job.feature, reference)
        metrics.inc("learning_processing_failed_total", labels={"feature": job.feature})
        job.status = "failed"
        job.error_code = "AUTOMATED_FEEDBACK_FAILED"
        if job.feature == "ai_speaking":
            from app.modules.speaking.enums import SpeakingExamState
            from app.modules.speaking.models import SpeakingExam

            exam = await db.scalar(
                select(SpeakingExam).where(
                    SpeakingExam.session_id == job.entity_id, SpeakingExam.student_id == job.user_id
                )
            )
            if exam:
                exam.status = SpeakingExamState.FAILED
        submission = (
            await db.get(WritingSubmission, job.entity_id) if job.feature == "ai_writing" else None
        )
        if submission and submission.status in (
            WritingSubmissionStatus.QUEUED,
            WritingSubmissionStatus.PROCESSING,
        ):
            submission.status = WritingSubmissionStatus.SUBMITTED
        await db.flush()

    @staticmethod
    async def validate_speaking_session(db, user, session_id):
        from app.modules.speaking.enums import SpeakingSessionState, SpeakingSessionType
        from app.modules.speaking.models import SpeakingSession

        session = await db.scalar(
            select(SpeakingSession).where(
                SpeakingSession.id == session_id, SpeakingSession.created_by_user_id == user.id
            )
        )
        if not session:
            raise AppException("Session introuvable.", "SESSION_NOT_FOUND", 404)
        if session.session_type != SpeakingSessionType.AI:
            raise AppException(
                "Cette session relève du suivi enseignant.",
                "AUTOMATED_FEEDBACK_NOT_APPLICABLE",
                409,
            )
        if session.status not in (SpeakingSessionState.COMPLETED, SpeakingSessionState.EXPIRED):
            raise AppException(
                "Terminez votre session avant de demander une évaluation.",
                "SESSION_NOT_COMPLETED",
                409,
            )

    @staticmethod
    async def speaking_feedback_usage(db, user_id, session_id):
        rows = await db.scalars(
            select(LearningUsage)
            .where(
                LearningUsage.user_id == user_id,
                LearningUsage.target_id == session_id,
                LearningUsage.feature.in_(("oral_practice_session", "ai_speaking")),
            )
            .order_by(LearningUsage.created_at.desc())
        )
        usage_by_feature = {}
        for row in rows:
            usage_by_feature.setdefault(row.feature, row)
        evaluation = usage_by_feature.get("ai_speaking")
        covered = "oral_practice_session" in usage_by_feature or (
            evaluation is not None and evaluation.status in ("reserved", "consumed")
        )
        return covered, evaluation

    @classmethod
    async def speaking_access(cls, db, user, session_id):
        await cls.validate_speaking_session(db, user, session_id)
        covered, _ = await cls.speaking_feedback_usage(db, user.id, session_id)
        decision = await LearningAccess.decision(db, user, "ai_speaking")
        if covered:
            decision.update(
                covered_by_session=True,
                allowed=decision["enabled"],
                credit_cost=0,
                requires_confirmation=False,
            )
        return decision

    @classmethod
    async def request_speaking(cls, db, user, session_id, confirmed=False):
        await JourneyService.lock_user(db, user.id)
        await cls.validate_speaking_session(db, user, session_id)
        job = await db.scalar(
            select(ProductionFeedbackJob).where(
                ProductionFeedbackJob.user_id == user.id,
                ProductionFeedbackJob.feature == "ai_speaking",
                ProductionFeedbackJob.entity_id == session_id,
            )
        )
        if job and job.status in ("queued", "processing", "completed"):
            return cls.response(job)
        from app.modules.speaking.models import SpeakingEvaluation

        existing_result = await db.scalar(
            select(SpeakingEvaluation.id)
            .where(
                SpeakingEvaluation.session_id == session_id,
                SpeakingEvaluation.student_id == user.id,
            )
            .order_by(SpeakingEvaluation.created_at.desc())
            .limit(1)
        )
        if existing_result:
            if job is None:
                job = ProductionFeedbackJob(
                    user_id=user.id, feature="ai_speaking", entity_id=session_id
                )
                db.add(job)
            job.status = "completed"
            job.result_id = existing_result
            job.error_code = None
            await db.flush()
            return cls.response(job)
        covered, usage = await cls.speaking_feedback_usage(db, user.id, session_id)
        if not covered:
            reference = usage.reference if usage else f"speaking-feedback:{session_id}"
            debit = await LearningAccess.consume(
                db, user, "ai_speaking", reference, confirmed=confirmed, reserve=True
            )
            debit.target_id = session_id
        if job is None:
            job = ProductionFeedbackJob(
                user_id=user.id, feature="ai_speaking", entity_id=session_id
            )
            db.add(job)
        job.status = "queued"
        job.error_code = None
        await db.flush()
        return cls.response(job)
