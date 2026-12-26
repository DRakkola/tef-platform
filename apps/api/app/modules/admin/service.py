"""Service layer for Admin Content Management, Media Assets, Versioning, and Audit Logging."""

import asyncio
import datetime
import hashlib
import io
import os
import re
import uuid
from typing import Any, ClassVar

import structlog
from sqlalchemy import and_, delete, false, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import AppException
from app.core.media_validation import validate_magic_bytes
from app.core.storage import StorageService
from app.modules.admin.enums import AuditAction, ContentStatus, MediaType, ReviewStatus
from app.modules.admin.listening_schemas import LISTENING_REMOVED_AT
from app.modules.admin.models import (
    AssessmentVersion,
    AuditEvent,
    ContentReview,
    ExerciseVersion,
    MediaAsset,
    QuestionVersion,
    WritingTaskVersion,
)
from app.modules.admin.question_versioning import (
    EDITABLE_DRAFT_STATUSES,
    current_snapshot,
    revision_is_pinned,
    write_snapshot,
)
from app.modules.admin.schemas import (
    AdminAssessmentCreate,
    AdminAssessmentUpdate,
    AdminExerciseCreate,
    AdminExerciseUpdate,
    AdminQuestionCreate,
    AdminSectionCreate,
    AdminSkillCreate,
    AdminSkillMetricsSummary,
    AdminSkillUpdate,
    AdminStandaloneQuestionCreate,
    AdminStandaloneQuestionUpdate,
    AdminStimulusCreate,
    AdminWritingTaskCreate,
    AdminWritingTaskUpdate,
    ContentReviewDecision,
    SkillUsageCounts,
    ValidationIssue,
)
from app.modules.assessments.diagnostic_policy import as_utc
from app.modules.assessments.enums import AssessmentType, QuestionType
from app.modules.assessments.models import (
    Assessment,
    AssessmentSection,
    AssessmentSectionQuestion,
    Attempt,
    Question,
    QuestionOption,
    QuestionSkillTag,
    QuestionValidation,
    Skill,
    Stimulus,
)
from app.modules.learning.models import Exercise, ExerciseSkill
from app.modules.users.models import User, UserRole
from app.modules.writing.models import WritingTask

logger = structlog.get_logger("tef-api.admin.service")


class AuditService:
    """Service to record and query immutable security and operational audit logs."""

    @staticmethod
    async def log_event(
        db: AsyncSession,
        actor_user_id: uuid.UUID | None,
        action: AuditAction | str,
        entity_type: str,
        entity_id: uuid.UUID | None,
        payload: dict[str, Any] | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> AuditEvent:
        """Record an administrative or security-sensitive audit entry."""
        action_str = action.value if isinstance(action, AuditAction) else str(action)
        event = AuditEvent(
            actor_user_id=actor_user_id,
            action=action_str,
            entity_type=entity_type,
            entity_id=entity_id,
            payload=payload or {},
            ip_address=ip_address,
            user_agent=user_agent,
            created_at=datetime.datetime.now(datetime.UTC),
        )
        db.add(event)
        await db.flush()
        logger.info(
            "audit_event_recorded",
            action=action_str,
            entity_type=entity_type,
            entity_id=str(entity_id) if entity_id else None,
            actor_id=str(actor_user_id) if actor_user_id else None,
        )
        return event

    @staticmethod
    async def list_logs(
        db: AsyncSession,
        action: str | None = None,
        entity_type: str | None = None,
        entity_id: uuid.UUID | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[AuditEvent], int]:
        """Query audit log entries with pagination."""
        stmt = select(AuditEvent).order_by(AuditEvent.created_at.desc())
        if action:
            stmt = stmt.where(AuditEvent.action == action)
        if entity_type:
            stmt = stmt.where(AuditEvent.entity_type == entity_type)
        if entity_id:
            stmt = stmt.where(AuditEvent.entity_id == entity_id)

        count_stmt = select(func.count(AuditEvent.id))
        if action:
            count_stmt = count_stmt.where(AuditEvent.action == action)
        if entity_type:
            count_stmt = count_stmt.where(AuditEvent.entity_type == entity_type)
        if entity_id:
            count_stmt = count_stmt.where(AuditEvent.entity_id == entity_id)

        total = (await db.execute(count_stmt)).scalar() or 0
        paged_stmt = stmt.offset((page - 1) * page_size).limit(page_size)
        items = list((await db.execute(paged_stmt)).scalars().all())
        return items, total


class MediaAssetService:
    """Service managing MinIO media uploads and presigned access for exam content."""

    ALLOWED_AUDIO_MIMES: ClassVar[set[str]] = {
        "audio/mpeg",
        "audio/mp3",
        "audio/wav",
        "audio/ogg",
        "audio/mp4",
        "audio/x-m4a",
        "audio/aac",
    }
    ALLOWED_IMAGE_MIMES: ClassVar[set[str]] = {
        "image/png",
        "image/jpeg",
        "image/jpg",
        "image/webp",
    }
    MAX_AUDIO_SIZE = 50 * 1024 * 1024  # 50 MB
    MAX_IMAGE_SIZE = 10 * 1024 * 1024  # 10 MB

    @classmethod
    async def upload_asset(
        cls,
        db: AsyncSession,
        title: str,
        media_type: MediaType,
        file_bytes: bytes,
        filename: str,
        content_type: str,
        uploader_id: uuid.UUID | None,
        storage: StorageService,
    ) -> MediaAsset:
        """Validate, save media to MinIO, and register metadata record."""
        # Sanitize filename against path traversal
        raw_basename = os.path.basename(filename)
        clean_name = re.sub(r"[^a-zA-Z0-9._-]", "_", raw_basename)[:100]
        if not clean_name:
            clean_name = "media_asset"

        # Validate MIME type and size
        if media_type == MediaType.AUDIO:
            if content_type not in cls.ALLOWED_AUDIO_MIMES:
                raise AppException(
                    message=f"Unsupported audio type: {content_type}. Allowed: {cls.ALLOWED_AUDIO_MIMES}",
                    code="INVALID_MIME_TYPE",
                    status_code=400,
                )
            if len(file_bytes) > cls.MAX_AUDIO_SIZE:
                raise AppException(
                    message=f"Audio file exceeds 50MB limit: {len(file_bytes)} bytes",
                    code="FILE_TOO_LARGE",
                    status_code=400,
                )
        elif media_type == MediaType.IMAGE:
            if content_type not in cls.ALLOWED_IMAGE_MIMES:
                raise AppException(
                    message=f"Unsupported image type: {content_type}. Allowed: {cls.ALLOWED_IMAGE_MIMES}",
                    code="INVALID_MIME_TYPE",
                    status_code=400,
                )
            if len(file_bytes) > cls.MAX_IMAGE_SIZE:
                raise AppException(
                    message=f"Image file exceeds 10MB limit: {len(file_bytes)} bytes",
                    code="FILE_TOO_LARGE",
                    status_code=400,
                )
            if content_type == "image/jpg":
                content_type = "image/jpeg"
            validate_magic_bytes(io.BytesIO(file_bytes), content_type)

        # Upload private object to MinIO via storage service
        file_ext = os.path.splitext(clean_name)[1]
        if media_type == MediaType.IMAGE:
            file_ext = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}[
                content_type
            ]
        object_key = storage.upload_file(
            file_obj=io.BytesIO(file_bytes),
            content_type=content_type,
            folder="media",
            file_extension=file_ext,
        )

        now = datetime.datetime.now(datetime.UTC)
        asset = MediaAsset(
            title=title,
            filename=clean_name,
            content_type=content_type,
            file_size=len(file_bytes),
            checksum=hashlib.sha256(file_bytes).hexdigest(),
            storage_object_key=object_key,
            bucket="tef-private",
            media_type=media_type,
            is_public=False,
            uploaded_by_user_id=uploader_id,
            created_at=now,
            updated_at=now,
        )
        db.add(asset)
        await db.flush()

        await AuditService.log_event(
            db=db,
            actor_user_id=uploader_id,
            action=AuditAction.CREATE,
            entity_type="media_asset",
            entity_id=asset.id,
            payload={
                "filename": asset.filename,
                "size": asset.file_size,
                "content_type": asset.content_type,
            },
        )
        return asset

    @staticmethod
    async def get_presigned_download_url(
        db: AsyncSession,
        asset_id: uuid.UUID,
        storage: StorageService,
        expires_in_seconds: int = 3600,
    ) -> str:
        """Generate short-lived presigned download URL for private asset."""
        stmt = select(MediaAsset).where(MediaAsset.id == asset_id)
        asset = (await db.execute(stmt)).scalar_one_or_none()
        if not asset:
            raise AppException(
                message="Media asset not found",
                code="ASSET_NOT_FOUND",
                status_code=404,
            )

        url = await asyncio.to_thread(
            storage.generate_presigned_url,
            object_key=asset.storage_object_key,
            expiration_seconds=expires_in_seconds,
        )
        return url

    @staticmethod
    async def list_assets(
        db: AsyncSession,
        media_type: MediaType | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[MediaAsset], int]:
        """List media assets."""
        stmt = select(MediaAsset).order_by(MediaAsset.created_at.desc())
        if media_type:
            stmt = stmt.where(MediaAsset.media_type == media_type)

        count_stmt = select(func.count(MediaAsset.id))
        if media_type:
            count_stmt = count_stmt.where(MediaAsset.media_type == media_type)

        total = (await db.execute(count_stmt)).scalar() or 0
        paged = stmt.offset((page - 1) * page_size).limit(page_size)
        items = list((await db.execute(paged)).scalars().all())
        return items, total

    @staticmethod
    async def delete_asset(
        db: AsyncSession,
        asset_id: uuid.UUID,
        storage: StorageService,
        actor_id: uuid.UUID | None = None,
    ) -> None:
        """Delete media asset from MinIO and remove record."""
        stmt = select(MediaAsset).where(MediaAsset.id == asset_id)
        asset = (await db.execute(stmt)).scalar_one_or_none()
        if not asset:
            raise AppException(message="Media asset not found", code="NOT_FOUND", status_code=404)

        from app.modules.assessments.bank_models import QuestionBankAsset

        if await db.scalar(
            select(QuestionBankAsset.id)
            .where(QuestionBankAsset.media_asset_id == asset_id)
            .limit(1)
        ):
            raise AppException(
                "Media asset is pinned by a question-bank revision", "ASSET_IN_USE", 409
            )

        try:
            storage.delete_file(asset.storage_object_key)
        except Exception as e:  # noqa: BLE001
            logger.warning(
                "failed_to_delete_storage_object", key=asset.storage_object_key, error=str(e)
            )

        await db.delete(asset)
        await db.flush()

        await AuditService.log_event(
            db=db,
            actor_user_id=actor_id,
            action=AuditAction.DELETE,
            entity_type="media_asset",
            entity_id=asset_id,
            payload={"filename": asset.filename},
        )


class PublishingValidationEngine:
    """Fail-closed assessment validation engine ensuring content integrity before release."""

    @staticmethod
    async def validate_assessment(
        db: AsyncSession,
        assessment_id: uuid.UUID,
    ) -> tuple[bool, list[ValidationIssue], list[ValidationIssue]]:
        errors: list[ValidationIssue] = []
        warnings: list[ValidationIssue] = []

        stmt = (
            select(Assessment)
            .where(Assessment.id == assessment_id)
            .options(
                selectinload(Assessment.sections)
                .selectinload(AssessmentSection.questions)
                .selectinload(Question.options),
                selectinload(Assessment.sections)
                .selectinload(AssessmentSection.questions)
                .selectinload(Question.skill_tags),
            )
        )
        asmt = (await db.execute(stmt)).scalar_one_or_none()
        if not asmt:
            errors.append(ValidationIssue(field="assessment", message="Assessment not found"))
            return False, errors, warnings

        # 1. Assessment duration
        if asmt.duration_seconds <= 0:
            errors.append(
                ValidationIssue(
                    field="duration_seconds",
                    message="Assessment duration must be greater than 0 seconds",
                )
            )

        if asmt.template_config:
            from app.modules.assessments.template_service import check_readiness

            try:
                if asmt.sections or asmt.is_diagnostic:
                    raise AppException(
                        "Les sections fixes sont incompatibles avec un modèle.",
                        "FIXED_SECTIONS_PRESENT",
                        409,
                    )
                await check_readiness(db, asmt)
            except AppException as exc:
                errors.append(ValidationIssue(field="template_config", message=exc.message))
            return not errors, errors, warnings

        # Adaptive diagnostics draw from the reviewed reading pool rather than sections.
        if asmt.is_diagnostic:
            from app.modules.assessments.diagnostic_readiness import diagnostic_bank_readiness
            from app.modules.assessments.schemas import AdaptiveDiagnosticConfig

            if asmt.assessment_type != AssessmentType.READING:
                errors.append(
                    ValidationIssue(
                        field="assessment_type",
                        message="Le diagnostic public doit être un diagnostic de lecture.",
                    )
                )
            try:
                config = AdaptiveDiagnosticConfig.from_assessment(asmt.adaptive_config)
            except ValueError:
                errors.append(
                    ValidationIssue(
                        field="adaptive_config", message="Les paramètres adaptatifs sont invalides."
                    )
                )
                return False, errors, warnings
            readiness = await diagnostic_bank_readiness(db, config)
            errors.extend(
                ValidationIssue(field="diagnostic_bank", message=reason)
                for reason in readiness.blocking_reasons
            )
            return not errors, errors, warnings

        # 2. Section presence
        if not asmt.sections:
            errors.append(
                ValidationIssue(
                    field="sections", message="Assessment must contain at least one section"
                )
            )
            return False, errors, warnings

        # 3. Sections sequential ordering
        order_indices = [sec.order_index for sec in asmt.sections]
        if len(set(order_indices)) != len(order_indices):
            warnings.append(
                ValidationIssue(
                    field="sections",
                    message="Sections contain duplicate order indices",
                    severity="warning",
                )
            )

        total_questions = 0
        from app.modules.assessments.publication_views import section_views

        for s_idx, sec in enumerate(await section_views(db, asmt)):
            if not sec.questions:
                errors.append(
                    ValidationIssue(
                        field=f"sections[{s_idx}]",
                        message=f"Section '{sec.title}' contains 0 questions. All published sections must have questions.",
                    )
                )
                continue

            total_questions += len(sec.questions)

            for q_idx, q in enumerate(sec.questions):
                prefix = f"sections[{s_idx}].questions[{q_idx}]"

                if not q.prompt or not q.prompt.strip():
                    errors.append(
                        ValidationIssue(
                            field=f"{prefix}.prompt", message="Question prompt cannot be empty"
                        )
                    )

                if q.points <= 0:
                    errors.append(
                        ValidationIssue(
                            field=f"{prefix}.points",
                            message="Question points must be greater than 0",
                        )
                    )

                if q.difficulty < 1 or q.difficulty > 5:
                    errors.append(
                        ValidationIssue(
                            field=f"{prefix}.difficulty",
                            message="Difficulty must be between 1 and 5",
                        )
                    )

                # Options validation
                if q.question_type in (QuestionType.SINGLE_CHOICE, QuestionType.MULTIPLE_CHOICE):
                    if len(q.options) < 2:
                        errors.append(
                            ValidationIssue(
                                field=f"{prefix}.options",
                                message=f"Question '{q.prompt[:30]}...' must have at least 2 options",
                            )
                        )
                    correct_count = sum(1 for opt in q.options if opt.is_correct)
                    if q.question_type == QuestionType.SINGLE_CHOICE:
                        if correct_count != 1:
                            errors.append(
                                ValidationIssue(
                                    field=f"{prefix}.options",
                                    message=f"Single-choice question must have exactly 1 correct option (found {correct_count})",
                                )
                            )
                    elif q.question_type == QuestionType.MULTIPLE_CHOICE and correct_count < 1:
                        errors.append(
                            ValidationIssue(
                                field=f"{prefix}.options",
                                message="Multiple-choice question must have at least 1 correct option",
                            )
                        )

        if total_questions == 0:
            errors.append(
                ValidationIssue(field="questions", message="Assessment contains no questions")
            )

        is_valid = len(errors) == 0
        return is_valid, errors, warnings


BANK_MODALITIES = ("reading", "listening")
PRODUCTION_TYPES = ("long_text", "spoken_response", "interaction")


async def validate_bank_content(db, payload):
    from app.modules.assessments.models import TaskType

    for model, key in ((TaskType, payload.task_type_id), (Stimulus, payload.stimulus_id)):
        if (
            key
            and (await db.scalar(select(model.modality).where(model.id == key)))
            not in BANK_MODALITIES
        ):
            raise AppException(
                "La banque est réservée à la CE et à la CO.", "INVALID_MODALITY", 422
            )
    if payload.response_type in PRODUCTION_TYPES or payload.question_type in PRODUCTION_TYPES:
        raise AppException("Type de réponse hors CE et CO.", "INVALID_RESPONSE_TYPE", 422)


class AdminContentService:
    """Production-grade content management service with lifecycle & versioning."""

    # --- Assessments ---

    @staticmethod
    async def create_assessment(
        db: AsyncSession,
        payload: AdminAssessmentCreate,
        actor_id: uuid.UUID | None = None,
    ) -> Assessment:
        """Create new assessment in draft status."""
        now = datetime.datetime.now(datetime.UTC)
        asmt = Assessment(
            title=payload.title,
            description=payload.description,
            assessment_type=payload.assessment_type,
            duration_seconds=payload.duration_seconds,
            navigation_policy=payload.navigation_policy,
            scoring_policy=payload.scoring_policy,
            max_attempts=payload.max_attempts,
            pass_percentage=payload.pass_percentage,
            status=ContentStatus.DRAFT.value
            if payload.status == ContentStatus.PUBLISHED
            else payload.status.value,
            version=1,
            is_published=False,
            is_diagnostic=payload.is_diagnostic,
            cefr_calibration=payload.cefr_calibration.model_dump(mode="json")
            if payload.cefr_calibration
            else None,
            adaptive_config=(
                payload.adaptive_config.model_dump(mode="json")
                if payload.adaptive_config is not None
                else None
            ),
            created_by_user_id=actor_id,
            updated_by_user_id=actor_id,
            created_at=now,
            updated_at=now,
        )
        db.add(asmt)
        await db.flush()

        await AuditService.log_event(
            db=db,
            actor_user_id=actor_id,
            action=AuditAction.CREATE,
            entity_type="assessment",
            entity_id=asmt.id,
            payload={
                "title": asmt.title,
                "type": asmt.assessment_type.value,
                "status": asmt.status,
            },
        )
        if payload.status == ContentStatus.PUBLISHED:
            return await AdminContentService.publish_assessment(db, asmt.id, actor_id)
        return await AdminContentService.get_assessment_with_tree(db, asmt.id)

    @staticmethod
    async def update_assessment(
        db: AsyncSession,
        assessment_id: uuid.UUID,
        payload: AdminAssessmentUpdate,
        actor_id: uuid.UUID | None = None,
    ) -> Assessment:
        """Update draft assessment. Published assessments must be forked to a new version."""
        asmt = await AdminContentService.get_assessment_with_tree(db, assessment_id)

        # Check attempts. Config-only updates (diagnostic flags / adaptive tuning)
        # stay editable on published assessments; content fields do not.
        attempt_count = (
            await db.execute(
                select(func.count(Attempt.id)).where(Attempt.assessment_id == assessment_id)
            )
        ).scalar() or 0
        if asmt.is_published and (attempt_count > 0 or not asmt.is_diagnostic):
            content_fields_changed = any(
                value is not None
                for value in (
                    payload.title,
                    payload.description,
                    payload.duration_seconds,
                    payload.navigation_policy,
                    payload.scoring_policy,
                    payload.max_attempts,
                    payload.pass_percentage,
                    payload.status,
                )
            )
            if content_fields_changed:
                # Immutability safeguard: cannot mutate published assessment with attempts
                raise AppException(
                    message="Cannot directly modify a published assessment with existing student attempts. Create a new draft version.",
                    code="IMMUTABLE_CONTENT",
                    status_code=409,
                )

        if payload.title is not None:
            asmt.title = payload.title
        if payload.description is not None:
            asmt.description = payload.description
        if payload.duration_seconds is not None:
            asmt.duration_seconds = payload.duration_seconds
        if payload.navigation_policy is not None:
            asmt.navigation_policy = payload.navigation_policy
        if payload.scoring_policy is not None:
            asmt.scoring_policy = payload.scoring_policy
        if payload.max_attempts is not None:
            asmt.max_attempts = payload.max_attempts
        if payload.pass_percentage is not None:
            asmt.pass_percentage = payload.pass_percentage
        if payload.status is not None and payload.status != ContentStatus.PUBLISHED:
            asmt.status = payload.status.value
            asmt.is_published = False
        if payload.is_diagnostic is not None:
            asmt.is_diagnostic = payload.is_diagnostic
        if payload.adaptive_config is not None:
            asmt.adaptive_config = payload.adaptive_config.model_dump(mode="json")
        if "cefr_calibration" in payload.model_fields_set:
            if asmt.is_published:
                raise AppException(
                    "Créez une nouvelle version pour modifier l’étalonnage.",
                    "ASSESSMENT_VERSION_FROZEN",
                    409,
                )
            asmt.cefr_calibration = (
                payload.cefr_calibration.model_dump(mode="json")
                if payload.cefr_calibration
                else None
            )

        asmt.updated_by_user_id = actor_id
        asmt.updated_at = datetime.datetime.now(datetime.UTC)
        await db.flush()

        await AuditService.log_event(
            db=db,
            actor_user_id=actor_id,
            action=AuditAction.UPDATE,
            entity_type="assessment",
            entity_id=asmt.id,
            payload={"title": asmt.title, "version": asmt.version, "status": asmt.status},
        )
        if payload.status == ContentStatus.PUBLISHED:
            return await AdminContentService.publish_assessment(db, asmt.id, actor_id)
        return asmt

    @staticmethod
    async def publish_assessment(
        db: AsyncSession,
        assessment_id: uuid.UUID,
        actor_id: uuid.UUID | None = None,
    ) -> Assessment:
        """Validate and publish an assessment, freezing an immutable AssessmentVersion snapshot."""
        await db.execute(
            select(Assessment.id).where(Assessment.id == assessment_id).with_for_update()
        )
        # 1. Run fail-closed publishing validation
        is_valid, errors, warnings = await PublishingValidationEngine.validate_assessment(
            db, assessment_id
        )
        if not is_valid:
            raise AppException(
                message="Assessment validation failed before publishing",
                code="PUBLISHING_VALIDATION_FAILED",
                status_code=422,
                details=[
                    {
                        "errors": [e.model_dump() for e in errors],
                        "warnings": [w.model_dump() for w in warnings],
                    }
                ],
            )

        asmt = await AdminContentService.get_assessment_with_tree(db, assessment_id)

        from app.modules.assessments.publication_views import freeze_sections, section_views

        # Freeze once; republishing a published version must not replace its snapshot.
        if asmt.is_published and await db.scalar(
            select(AssessmentVersion.id).where(
                AssessmentVersion.assessment_id == asmt.id,
                AssessmentVersion.version == asmt.version,
            )
        ):
            return asmt
        try:
            async with db.begin_nested():
                await freeze_sections(db, asmt, actor_id)
        except AppException as exc:
            if exc.code != "PUBLISHED_METADATA_INVALID" or not isinstance(exc.details, dict):
                raise
            raise AppException(
                "Assessment metadata failed publication validation",
                "PUBLISHING_VALIDATION_FAILED",
                422,
                details=[
                    {
                        "errors": [
                            {"field": issue.split(":")[0], "message": issue, "severity": "error"}
                            for issue in exc.details["issues"]
                        ],
                        "warnings": [],
                    }
                ],
            ) from exc

        # 2. Build sections snapshot
        sections_snapshot = []
        for sec in await section_views(db, asmt, publishing=True):
            questions_data = []
            for q in sec.questions:
                options_data = [
                    {
                        "id": str(opt.id),
                        "content": opt.content,
                        "order_index": opt.order_index,
                        "is_correct": opt.is_correct,
                        "explanation": opt.explanation,
                    }
                    for opt in q.options
                ]
                questions_data.append(
                    {
                        "id": str(q.id),
                        "question_group_version_id": str(q.question_group_version_id)
                        if getattr(q, "question_group_version_id", None)
                        else None,
                        "question_version_id": str(q.question_version_id)
                        if getattr(q, "question_version_id", None)
                        else None,
                        "prompt": q.prompt,
                        "question_type": getattr(q.question_type, "value", q.question_type),
                        "difficulty": q.difficulty,
                        "level": q.level,
                        "points": q.points,
                        "penalty_points": q.penalty_points,
                        "explanation": q.explanation,
                        "media_url": q.media_url,
                        "order_index": q.order_index,
                        "options": options_data,
                    }
                )
            sections_snapshot.append(
                {
                    "id": str(sec.id),
                    "title": sec.title,
                    "instructions": sec.instructions,
                    "order_index": sec.order_index,
                    "time_limit_seconds": sec.duration_seconds,
                    "media_url": sec.media_url,
                    "passage_text": sec.passage_text,
                    "questions": questions_data,
                }
            )

        from app.modules.assessments.playback_schedule import fixed_schedule

        await fixed_schedule(db, sections_snapshot, asmt.duration_seconds)
        if asmt.cefr_calibration:
            from app.modules.assessments.cefr_calibration import AssessmentCalibration

            calibration = AssessmentCalibration.model_validate(asmt.cefr_calibration)
            allowed = (
                {"reading", "listening"}
                if asmt.assessment_type.value == "mixed"
                else {asmt.assessment_type.value}
            )
            configured = [
                key for item in calibration.modalities.values() for key in item.question_ids
            ]
            questions = {
                question["id"] for section in sections_snapshot for question in section["questions"]
            }
            if (
                asmt.is_diagnostic
                or set(calibration.modalities) != allowed
                or set(configured) != questions
                or len(configured) != len(questions)
            ):
                raise AppException(
                    "L’étalonnage doit couvrir chaque question et chaque modalité une seule fois.",
                    "INVALID_ASSESSMENT_CALIBRATION",
                    422,
                )

        # 3. Never overwrite a published assessment revision.
        existing_version = (
            await db.execute(
                select(AssessmentVersion).where(
                    AssessmentVersion.assessment_id == asmt.id,
                    AssessmentVersion.version == asmt.version,
                )
            )
        ).scalar_one_or_none()

        if existing_version:
            raise AppException(
                "Create a new assessment revision before publishing changes.",
                "CONCURRENT_MODIFICATION_CONFLICT",
                409,
            )
        else:
            version_record = AssessmentVersion(
                assessment_id=asmt.id,
                version=asmt.version,
                title=asmt.title,
                description=asmt.description,
                assessment_type=asmt.assessment_type.value,
                duration_seconds=asmt.duration_seconds,
                navigation_policy=asmt.navigation_policy.value,
                scoring_policy=asmt.scoring_policy.value,
                pass_percentage=asmt.pass_percentage,
                sections_snapshot=sections_snapshot,
                template_config=asmt.template_config,
                cefr_calibration=asmt.cefr_calibration,
                created_by_user_id=actor_id,
                created_at=datetime.datetime.now(datetime.UTC),
            )
            db.add(version_record)

        # 4. Transition assessment
        asmt.status = ContentStatus.PUBLISHED.value
        asmt.is_published = True
        asmt.updated_by_user_id = actor_id
        asmt.updated_at = datetime.datetime.now(datetime.UTC)
        await db.flush()

        await AuditService.log_event(
            db=db,
            actor_user_id=actor_id,
            action=AuditAction.PUBLISH,
            entity_type="assessment",
            entity_id=asmt.id,
            payload={"version": asmt.version, "title": asmt.title},
        )
        if asmt.forked_from_id:
            parent = await db.get(Assessment, asmt.forked_from_id)
            if parent is not None and parent.is_published:
                await AdminContentService.transition_assessment_lifecycle(
                    db, parent.id, ContentStatus.ARCHIVED, actor_id
                )
        return asmt

    @staticmethod
    async def fork_new_assessment_version(
        db: AsyncSession,
        assessment_id: uuid.UUID,
        actor_id: uuid.UUID | None = None,
    ) -> Assessment:
        """Fork a new draft version from an existing assessment."""
        from app.modules.admin.assessment_management import clone_definition

        clone = await clone_definition(db, assessment_id, actor_id)
        return await AdminContentService.get_assessment_with_tree(db, clone.id)

    @staticmethod
    async def list_assessment_versions(
        db: AsyncSession,
        assessment_id: uuid.UUID,
    ) -> list[AssessmentVersion]:
        stmt = (
            select(AssessmentVersion)
            .where(AssessmentVersion.assessment_id == assessment_id)
            .order_by(AssessmentVersion.version.desc())
        )
        return list((await db.execute(stmt)).scalars().all())

    @staticmethod
    async def transition_assessment_lifecycle(
        db: AsyncSession,
        assessment_id: uuid.UUID,
        new_status: ContentStatus,
        actor_id: uuid.UUID | None = None,
    ) -> Assessment:
        """Explicitly transition content lifecycle."""
        if new_status == ContentStatus.PUBLISHED:
            return await AdminContentService.publish_assessment(db, assessment_id, actor_id)

        stmt = select(Assessment).where(Assessment.id == assessment_id)
        asmt = (await db.execute(stmt)).scalar_one_or_none()
        if not asmt:
            raise AppException(message="Assessment not found", code="NOT_FOUND", status_code=404)

        old_status = asmt.status
        asmt.status = new_status.value
        asmt.is_published = new_status == ContentStatus.PUBLISHED
        asmt.updated_by_user_id = actor_id
        asmt.updated_at = datetime.datetime.now(datetime.UTC)
        await db.flush()

        action = AuditAction.ARCHIVE if new_status == ContentStatus.ARCHIVED else AuditAction.UPDATE
        await AuditService.log_event(
            db=db,
            actor_user_id=actor_id,
            action=action,
            entity_type="assessment",
            entity_id=asmt.id,
            payload={
                "old_status": old_status,
                "new_status": new_status.value,
                "version": asmt.version,
            },
        )
        return asmt

    @staticmethod
    async def get_assessment_with_tree(db: AsyncSession, assessment_id: uuid.UUID) -> Assessment:
        """Fetch assessment with sections, questions, options, and skill tags."""
        stmt = (
            select(Assessment)
            .where(Assessment.id == assessment_id)
            .options(
                selectinload(Assessment.sections)
                .selectinload(AssessmentSection.questions)
                .selectinload(Question.options),
                selectinload(Assessment.sections)
                .selectinload(AssessmentSection.questions)
                .selectinload(Question.skill_tags),
                selectinload(Assessment.sections)
                .selectinload(AssessmentSection.questions)
                .selectinload(Question.stimulus),
                selectinload(Assessment.sections)
                .selectinload(AssessmentSection.questions)
                .selectinload(Question.validations),
                selectinload(Assessment.sections)
                .selectinload(AssessmentSection.questions)
                .selectinload(Question.provenance),
            )
        )
        asmt = (await db.execute(stmt)).scalar_one_or_none()
        if not asmt:
            raise AppException(message="Assessment not found", code="NOT_FOUND", status_code=404)
        return asmt

    @staticmethod
    async def list_admin_assessments(
        db: AsyncSession,
        status_filter: ContentStatus | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Assessment], int]:
        """List assessments for administration."""
        stmt = (
            select(Assessment)
            .options(
                selectinload(Assessment.sections)
                .selectinload(AssessmentSection.questions)
                .selectinload(Question.options),
                selectinload(Assessment.sections)
                .selectinload(AssessmentSection.questions)
                .selectinload(Question.skill_tags),
                selectinload(Assessment.sections)
                .selectinload(AssessmentSection.questions)
                .selectinload(Question.stimulus),
                selectinload(Assessment.sections)
                .selectinload(AssessmentSection.questions)
                .selectinload(Question.validations),
                selectinload(Assessment.sections)
                .selectinload(AssessmentSection.questions)
                .selectinload(Question.provenance),
            )
            .order_by(Assessment.created_at.desc())
        )
        if status_filter:
            stmt = stmt.where(Assessment.status == status_filter.value)

        count_stmt = select(func.count(Assessment.id))
        if status_filter:
            count_stmt = count_stmt.where(Assessment.status == status_filter.value)

        total = (await db.execute(count_stmt)).scalar() or 0
        paged = stmt.offset((page - 1) * page_size).limit(page_size)
        items = list((await db.execute(paged)).scalars().all())
        return items, total

    # --- Sections & Questions ---

    @staticmethod
    async def add_section(
        db: AsyncSession,
        assessment_id: uuid.UUID,
        payload: AdminSectionCreate,
        actor_id: uuid.UUID | None = None,
    ) -> AssessmentSection:
        """Add section to an assessment."""
        from app.modules.admin.assessment_management import require_editable

        assessment = await AdminContentService.get_assessment_with_tree(db, assessment_id)
        await require_editable(db, assessment)
        now = datetime.datetime.now(datetime.UTC)
        sec = AssessmentSection(
            assessment_id=assessment_id,
            title=payload.title,
            instructions=payload.instructions,
            order_index=payload.order_index,
            duration_seconds=payload.time_limit_seconds,
            media_url=payload.media_url,
            passage_text=payload.passage_text,
            created_at=now,
            updated_at=now,
        )
        db.add(sec)
        await db.flush()

        await AuditService.log_event(
            db=db,
            actor_user_id=actor_id,
            action=AuditAction.CREATE,
            entity_type="section",
            entity_id=sec.id,
            payload={"assessment_id": str(assessment_id), "title": sec.title},
        )
        return sec

    @staticmethod
    async def add_question(
        db: AsyncSession,
        section_id: uuid.UUID | None,
        payload: AdminQuestionCreate,
        actor_id: uuid.UUID | None = None,
    ) -> Question:
        await validate_bank_content(db, payload)
        if section_id is not None:
            from app.modules.admin.assessment_management import require_editable

            section = await db.get(AssessmentSection, section_id)
            if section is None:
                raise AppException("Section introuvable.", "NOT_FOUND", 404)
            assessment = await db.get(Assessment, section.assessment_id)
            if assessment is not None:
                await require_editable(db, assessment)
        now = datetime.datetime.now(datetime.UTC)
        stim_id = getattr(payload, "stimulus_id", None)
        stim_text = getattr(payload, "stimulus_text", None)
        if not stim_id and stim_text and stim_text.strip():
            modality_val = "reading"
            if getattr(payload, "audio_url", None) or (payload.tef_section or "").startswith("CO"):
                modality_val = "listening"
            from app.modules.admin.schemas import AdminStimulusCreate

            stim_create = AdminStimulusCreate(
                title=getattr(payload, "stimulus_title", None) or f"Document {payload.level}",
                modality=modality_val,
                content_text=stim_text.strip(),
                media_url=getattr(payload, "media_url", None)
                or getattr(payload, "audio_url", None),
                text_format="markdown",
            )
            created_stim = await AdminContentService.create_stimulus(
                db, stim_create, actor_id=actor_id
            )
            stim_id = created_stim.id

        if payload.external_id and await db.scalar(
            select(Question.id).where(Question.external_id == payload.external_id)
        ):
            raise AppException("Portable question ID already exists", "EXTERNAL_ID_CONFLICT", 409)
        q = Question(
            stimulus_id=stim_id,
            tef_section=payload.tef_section,
            external_id=payload.external_id,
            source_revision=payload.source_revision,
            bank_payload=payload.bank_payload,
            question_type=payload.question_type,
            response_type=getattr(payload, "response_type", "single_choice"),
            prompt=payload.prompt,
            instructions=getattr(payload, "instructions", None),
            media_url=payload.media_url or payload.audio_url,
            order_index=payload.order_index,
            difficulty=payload.difficulty,
            difficulty_rating=getattr(payload, "difficulty_rating", None),
            level=payload.level,
            target_cefr=getattr(payload, "target_cefr", None),
            cognitive_complexity=getattr(payload, "cognitive_complexity", None),
            explanation=payload.explanation,
            points=payload.points,
            penalty_points=payload.penalty_points,
            scoring_payload=getattr(payload, "scoring_payload", None),
            is_live_delivered=getattr(payload, "is_live_delivered", False),
            item_hash=getattr(payload, "item_hash", None),
            task_type_id=getattr(payload, "task_type_id", None),
            status=ContentStatus.DRAFT.value,
            version=1,
            created_by_user_id=actor_id,
            updated_by_user_id=actor_id,
            created_at=now,
            updated_at=now,
        )
        db.add(q)
        await db.flush()
        if not q.tef_section:
            raise AppException(
                "Choisissez une section TEF pour cette question.", "TEF_SECTION_REQUIRED", 422
            )

        if section_id:
            asq = AssessmentSectionQuestion(
                assessment_section_id=section_id,
                question_id=q.id,
                order_index=payload.order_index,
            )
            db.add(asq)

        for opt in payload.options:
            q_opt = QuestionOption(
                question_id=q.id,
                content=opt.content,
                order_index=opt.order_index,
                is_correct=opt.is_correct,
                explanation=opt.explanation,
                misconception_type=getattr(opt, "misconception_type", None),
                distractor_rationale=getattr(opt, "distractor_rationale", None),
                created_at=now,
                updated_at=now,
            )
            db.add(q_opt)

        if payload.skill_tags:
            from app.modules.admin.enums import SkillTagRole
            from app.modules.admin.tagging_service import TaggingValidationEngine

            await TaggingValidationEngine.validate_skill_tags(
                db=db,
                tags=payload.skill_tags,
                task_type_id=getattr(payload, "task_type_id", None),
            )
        for tag in payload.skill_tags:
            role_val = getattr(tag, "role", "primary")
            q_tag = QuestionSkillTag(
                question_id=q.id,
                skill_id=tag.skill_id,
                role=SkillTagRole(role_val) if isinstance(role_val, str) else role_val,
                weight=tag.weight,
                context=getattr(tag, "context", None),
                created_at=now,
                updated_at=now,
            )
            db.add(q_tag)

        await db.flush()

        try:
            from app.modules.assessments.question_validation import QuestionValidationEngine

            await QuestionValidationEngine.validate_and_persist(
                db=db,
                question=q,
                actor_id=actor_id,
                check_duplication=False,
            )
        except AppException, ValueError, TypeError, KeyError:
            logger.warning("question_validation_unavailable")

        await AuditService.log_event(
            db=db,
            actor_user_id=actor_id,
            action=AuditAction.CREATE,
            entity_type="question",
            entity_id=q.id,
            payload={
                "section_id": str(section_id) if section_id else None,
                "prompt": q.prompt[:50],
            },
        )
        return await AdminContentService.get_question(db, q.id)

    # --- Standalone Question Management ---

    @staticmethod
    async def get_question(
        db: AsyncSession, question_id: uuid.UUID, *, for_update: bool = False
    ) -> Question:
        stmt = (
            select(Question)
            .where(Question.id == question_id)
            .options(
                selectinload(Question.options),
                selectinload(Question.skill_tags).selectinload(QuestionSkillTag.skill),
                selectinload(Question.task_type),
                selectinload(Question.stimulus),
                selectinload(Question.provenance),
                selectinload(Question.validations),
            )
        )
        if for_update:
            stmt = stmt.with_for_update(of=Question).execution_options(populate_existing=True)
        q = (await db.execute(stmt)).scalar_one_or_none()
        if not q:
            raise AppException(message="Question not found", code="NOT_FOUND", status_code=404)
        return q

    @staticmethod
    async def validate_question(
        db: AsyncSession,
        question_id: uuid.UUID,
        actor_id: uuid.UUID | None = None,
    ) -> Any:
        """Validate question and persist audit trail in question_validations."""
        q = await AdminContentService.get_question(db, question_id)
        from app.modules.assessments.question_validation import QuestionValidationEngine

        return await QuestionValidationEngine.validate_and_persist(
            db=db,
            question=q,
            actor_id=actor_id,
            check_duplication=True,
        )

    @staticmethod
    async def list_questions(
        db: AsyncSession,
        section_id: uuid.UUID | None = None,
        modality: str | None = None,
        level: str | None = None,
        target_cefr: str | None = None,
        difficulty: int | None = None,
        question_type: QuestionType | None = None,
        response_type: str | None = None,
        status: str | None = None,
        task_type_id: uuid.UUID | None = None,
        search: str | None = None,
        validation_status: str | None = None,
        sort_by: str = "created_at",
        sort_order: str = "desc",
        page: int = 1,
        page_size: int = 20,
        tef_section: str | None = None,
    ) -> tuple[list[Question], int]:
        stmt = select(Question).options(
            selectinload(Question.options),
            selectinload(Question.skill_tags).selectinload(QuestionSkillTag.skill),
            selectinload(Question.task_type),
            selectinload(Question.stimulus),
            selectinload(Question.provenance),
            selectinload(Question.validations),
        )
        count_stmt = select(func.count(Question.id))
        from app.modules.assessments.models import TaskType

        bank = and_(
            Question.response_type.not_in(PRODUCTION_TYPES),
            or_(
                Question.task_type.has(TaskType.modality.in_(BANK_MODALITIES)),
                and_(
                    Question.task_type_id.is_(None),
                    or_(
                        Question.stimulus_id.is_(None),
                        Question.stimulus.has(Stimulus.modality.in_(BANK_MODALITIES)),
                    ),
                ),
            ),
        )
        # Default bank views are CE/CO. Explicit admin queries also cover imported modalities.
        if not modality or modality in BANK_MODALITIES:
            stmt = stmt.where(bank)
            count_stmt = count_stmt.where(bank)
        if status is None:
            visible = ~Question.stimulus.has(
                Stimulus.source_metadata[LISTENING_REMOVED_AT].as_string().is_not(None)
            )
            stmt = stmt.where(visible)
            count_stmt = count_stmt.where(visible)

        if modality:
            # A classified task is authoritative; unclassified items use their
            # shared stimulus. EXISTS avoids duplicating rows and pagination.
            modality_clause = or_(
                Question.task_type.has(TaskType.modality == modality),
                and_(
                    Question.task_type_id.is_(None),
                    Question.stimulus.has(Stimulus.modality == modality),
                ),
                and_(
                    Question.task_type_id.is_(None),
                    Question.stimulus_id.is_(None),
                    Question.tef_section.startswith("CE" if modality == "reading" else "CO")
                    if modality in BANK_MODALITIES
                    else false(),
                ),
            )
            stmt = stmt.where(modality_clause)
            count_stmt = count_stmt.where(modality_clause)

        if tef_section:
            stmt = stmt.where(Question.tef_section == tef_section)
            count_stmt = count_stmt.where(Question.tef_section == tef_section)

        if section_id:
            stmt = stmt.join(
                AssessmentSectionQuestion,
                AssessmentSectionQuestion.question_id == Question.id,
            ).where(AssessmentSectionQuestion.assessment_section_id == section_id)
            count_stmt = count_stmt.join(
                AssessmentSectionQuestion,
                AssessmentSectionQuestion.question_id == Question.id,
            ).where(AssessmentSectionQuestion.assessment_section_id == section_id)
        if level:
            stmt = stmt.where(Question.level == level)
            count_stmt = count_stmt.where(Question.level == level)
        if target_cefr:
            stmt = stmt.where(Question.target_cefr == target_cefr)
            count_stmt = count_stmt.where(Question.target_cefr == target_cefr)
        if difficulty:
            stmt = stmt.where(Question.difficulty == difficulty)
            count_stmt = count_stmt.where(Question.difficulty == difficulty)
        if question_type:
            stmt = stmt.where(Question.question_type == question_type)
            count_stmt = count_stmt.where(Question.question_type == question_type)
        if response_type:
            stmt = stmt.where(Question.response_type == response_type)
            count_stmt = count_stmt.where(Question.response_type == response_type)
        if status:
            stmt = stmt.where(Question.status == status)
            count_stmt = count_stmt.where(Question.status == status)
        if task_type_id:
            stmt = stmt.where(Question.task_type_id == task_type_id)
            count_stmt = count_stmt.where(Question.task_type_id == task_type_id)
        if search:
            search_clause = Question.prompt.ilike(f"%{search}%")
            stmt = stmt.where(search_clause)
            count_stmt = count_stmt.where(search_clause)
        if validation_status:
            stmt = stmt.join(Question.validations).where(
                QuestionValidation.validation_status == validation_status
            )
            count_stmt = count_stmt.join(Question.validations).where(
                QuestionValidation.validation_status == validation_status
            )

        # Dynamic Sorting
        sort_col = getattr(Question, sort_by, Question.created_at)
        if sort_order.lower() == "asc":
            stmt = stmt.order_by(sort_col.asc())
        else:
            stmt = stmt.order_by(sort_col.desc())

        total = (await db.execute(count_stmt)).scalar() or 0
        paged = stmt.offset((page - 1) * page_size).limit(page_size)
        items = list((await db.execute(paged)).scalars().all())

        # Auto-audit unvalidated items so conformity status is immediately available
        from app.modules.assessments.question_validation import QuestionValidationEngine

        for q in items:
            if not q.validations or len(q.validations) == 0:
                try:
                    await QuestionValidationEngine.validate_and_persist(
                        db=db,
                        question=q,
                        check_duplication=False,
                    )
                except AppException, ValueError, TypeError, KeyError:
                    logger.warning("question_validation_unavailable")

        return items, total

    @staticmethod
    async def create_standalone_question(
        db: AsyncSession,
        payload: AdminStandaloneQuestionCreate,
        actor_id: uuid.UUID | None = None,
    ) -> Question:
        """Create a question directly from the Question Authoring Workspace."""
        from app.modules.admin.schemas import AdminQuestionCreate

        create_payload = AdminQuestionCreate(**payload.model_dump())
        return await AdminContentService.add_question(
            db=db,
            section_id=payload.section_id,
            payload=create_payload,
            actor_id=actor_id,
        )

    # --- Reusable Stimuli Management ---

    @staticmethod
    async def create_stimulus(
        db: AsyncSession,
        payload: AdminStimulusCreate,
        actor_id: uuid.UUID | None = None,
    ) -> Stimulus:
        """Keep the existing API while recording immutable stimulus revisions."""
        from app.modules.admin.bank_service import BankContentService

        return await BankContentService.create_stimulus(db, payload, actor_id)

    @staticmethod
    async def list_stimuli(
        db: AsyncSession,
        modality: str | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Stimulus], int]:
        visible = and_(
            Stimulus.modality.in_(BANK_MODALITIES),
            Stimulus.source_metadata[LISTENING_REMOVED_AT].as_string().is_(None),
        )
        stmt = select(Stimulus).where(visible).order_by(Stimulus.created_at.desc(), Stimulus.id)
        count_stmt = select(func.count(Stimulus.id)).where(visible)
        if modality:
            stmt = stmt.where(Stimulus.modality == modality)
            count_stmt = count_stmt.where(Stimulus.modality == modality)
        if search:
            search_clause = Stimulus.title.ilike(f"%{search}%") | Stimulus.content_text.ilike(
                f"%{search}%"
            )
            stmt = stmt.where(search_clause)
            count_stmt = count_stmt.where(search_clause)

        total = (await db.execute(count_stmt)).scalar() or 0
        paged = stmt.offset((page - 1) * page_size).limit(page_size)
        items = list((await db.execute(paged)).scalars().all())
        return items, total

    @staticmethod
    async def get_stimulus(db: AsyncSession, stimulus_id: uuid.UUID) -> Stimulus:
        stim = await db.scalar(select(Stimulus).where(Stimulus.id == stimulus_id))
        if not stim or (stim.source_metadata or {}).get(LISTENING_REMOVED_AT):
            raise AppException(message="Stimulus not found", code="NOT_FOUND", status_code=404)
        return stim

    @staticmethod
    async def update_question(
        db: AsyncSession,
        question_id: uuid.UUID,
        payload: AdminStandaloneQuestionUpdate,
        actor_id: uuid.UUID | None = None,
    ) -> Question:
        await validate_bank_content(db, payload)
        q = await AdminContentService.get_question(db, question_id, for_update=True)
        published = q.status == ContentStatus.PUBLISHED.value
        if not published and q.status not in EDITABLE_DRAFT_STATUSES:
            raise AppException(
                message=(
                    f"Cannot edit question in '{q.status}' status. "
                    "Return it to draft to make changes."
                ),
                code="CANNOT_EDIT_NON_DRAFT_QUESTION",
                status_code=400,
            )

        if not published and q.is_live_delivered:
            raise AppException(
                message="Cannot edit a delivered question in-place. Create a new draft version or fork to propose changes.",
                code="DELIVERED_QUESTION_IMMUTABLE",
                status_code=400,
            )

        expected_ver = payload.expected_version
        if expected_ver is not None and q.version != expected_ver:
            raise AppException(
                message=f"Question version conflict: current version is {q.version}, but request expected {expected_ver}.",
                code="CONCURRENT_MODIFICATION_CONFLICT",
                status_code=409,
            )
        if payload.expected_updated_at and as_utc(q.updated_at) != as_utc(
            payload.expected_updated_at
        ):
            raise AppException(
                "Cette question a été modifiée. Rechargez-la avant de réessayer.",
                "CONCURRENT_MODIFICATION_CONFLICT",
                409,
            )

        if not (payload.model_fields_set - {"expected_version", "expected_updated_at"}):
            return q
        snapshot = await current_snapshot(db, q)
        pinned = await revision_is_pinned(db, q, snapshot)
        if pinned and (published or snapshot is None):
            raise AppException(
                "Cette version est déjà utilisée. Créez une version brouillon pour la modifier.",
                "DELIVERED_QUESTION_IMMUTABLE",
                409,
            )
        if not published and payload.status == ContentStatus.PUBLISHED:
            raise AppException("Use the publication workflow.", "LIFECYCLE_STATE_CONFLICT", 409)
        if published and payload.status not in (None, ContentStatus.PUBLISHED):
            raise AppException(
                "Utilisez les actions du cycle de publication pour modifier le statut.",
                "LIFECYCLE_STATE_CONFLICT",
                409,
            )
        if pinned:
            # A draft may be referenced by a bank group. Keep that revision intact.
            q.version += 1
            snapshot = None

        if payload.prompt is not None:
            q.prompt = payload.prompt
        if payload.external_id and await db.scalar(
            select(Question.id).where(
                Question.external_id == payload.external_id, Question.id != q.id
            )
        ):
            raise AppException("Portable question ID already exists", "EXTERNAL_ID_CONFLICT", 409)
        for bank_field in ("external_id", "source_revision", "bank_payload"):
            if bank_field in payload.model_fields_set:
                setattr(q, bank_field, getattr(payload, bank_field))
        if payload.instructions is not None:
            q.instructions = payload.instructions
        if payload.question_type is not None:
            q.question_type = payload.question_type
        if payload.response_type is not None:
            q.response_type = payload.response_type
        if getattr(payload, "stimulus_id", None) is not None:
            q.stimulus_id = payload.stimulus_id

        if payload.stimulus_text is not None:
            st_text = payload.stimulus_text.strip()
            if q.stimulus:
                from app.modules.admin.bank_service import BankContentService
                from app.modules.assessments.bank_schemas import StimulusPatch

                await BankContentService.revise_stimulus(
                    db,
                    q.stimulus.id,
                    StimulusPatch(
                        expected_version=q.stimulus.version,
                        content_text=st_text,
                        title=payload.stimulus_title or q.stimulus.title,
                    ),
                    actor_id,
                )
            elif st_text:
                from app.modules.admin.schemas import AdminStimulusCreate

                modality_val = "reading"
                if (q.task_type and q.task_type.modality == "listening") or (
                    payload.tef_section or q.tef_section or ""
                ).startswith("CO"):
                    modality_val = "listening"
                stim_create = AdminStimulusCreate(
                    title=getattr(payload, "stimulus_title", None) or f"Document {q.level}",
                    modality=modality_val,
                    content_text=st_text,
                    media_url=q.media_url,
                    text_format="markdown",
                )
                created_stim = await AdminContentService.create_stimulus(
                    db, stim_create, actor_id=actor_id
                )
                q.stimulus_id = created_stim.id

        if payload.difficulty is not None:
            q.difficulty = payload.difficulty
        if getattr(payload, "difficulty_rating", None) is not None:
            q.difficulty_rating = payload.difficulty_rating
        if payload.level is not None:
            q.level = payload.level
        if getattr(payload, "target_cefr", None) is not None:
            q.target_cefr = payload.target_cefr
        if getattr(payload, "cognitive_complexity", None) is not None:
            q.cognitive_complexity = payload.cognitive_complexity
        if payload.explanation is not None:
            q.explanation = payload.explanation
        if payload.points is not None:
            q.points = payload.points
        if payload.penalty_points is not None:
            q.penalty_points = payload.penalty_points
        if getattr(payload, "scoring_payload", None) is not None:
            q.scoring_payload = payload.scoring_payload
        if payload.is_live_delivered is not None:
            q.is_live_delivered = payload.is_live_delivered
        if getattr(payload, "item_hash", None) is not None:
            q.item_hash = payload.item_hash
        if payload.media_url is not None:
            q.media_url = payload.media_url
        if payload.order_index is not None:
            q.order_index = payload.order_index
        if payload.status is not None:
            q.status = payload.status.value

        # Replace options if provided
        if payload.options is not None:
            from app.modules.admin.bank_question_edits import update_options

            await update_options(db, q, payload.options, actor_id)

        if payload.task_type_id is not None:
            q.task_type_id = payload.task_type_id
        if payload.tef_section is not None:
            q.tef_section = payload.tef_section

        # Replace skill tags if provided
        if payload.skill_tags is not None:
            from sqlalchemy import delete as sa_delete

            from app.modules.admin.enums import SkillTagRole
            from app.modules.admin.tagging_service import TaggingValidationEngine

            await TaggingValidationEngine.validate_skill_tags(
                db=db,
                tags=payload.skill_tags,
                task_type_id=q.task_type_id,
            )
            await db.execute(
                sa_delete(QuestionSkillTag).where(QuestionSkillTag.question_id == question_id)
            )
            now_tags = datetime.datetime.now(datetime.UTC)
            for tag in payload.skill_tags:
                role_val = getattr(tag, "role", "primary")
                q_tag = QuestionSkillTag(
                    question_id=q.id,
                    skill_id=tag.skill_id,
                    role=SkillTagRole(role_val) if isinstance(role_val, str) else role_val,
                    weight=tag.weight,
                    context=getattr(tag, "context", None),
                    created_at=now_tags,
                    updated_at=now_tags,
                )
                db.add(q_tag)

        q.updated_by_user_id = actor_id
        q.updated_at = datetime.datetime.now(datetime.UTC)
        await db.flush()

        # Reload relationships changed by foreign-key updates and bulk tag replacement.
        q = await AdminContentService.get_question(db, question_id, for_update=True)
        from app.modules.assessments.question_validation import QuestionValidationEngine

        if published:
            result = await QuestionValidationEngine.validate_and_persist(
                db=db, question=q, actor_id=actor_id, check_duplication=False
            )
            if result.blocking_error_count:
                raise AppException(
                    "Cette question publiée contient des erreurs bloquantes.",
                    "QUESTION_VALIDATION_FAILED",
                    422,
                    details={"issues": result.to_payload()},
                )
            write_snapshot(db, q, snapshot, actor_id, snapshot.changelog if snapshot else None)
        elif snapshot:
            write_snapshot(db, q, snapshot, actor_id, snapshot.changelog)

        try:
            if not published:
                await QuestionValidationEngine.validate_and_persist(
                    db=db, question=q, actor_id=actor_id, check_duplication=False
                )
        except AppException, ValueError, TypeError, KeyError:
            logger.warning("question_validation_unavailable")

        await AuditService.log_event(
            db=db,
            actor_user_id=actor_id,
            action=AuditAction.UPDATE,
            entity_type="question",
            entity_id=q.id,
            payload={"prompt": q.prompt[:50], "version": q.version},
        )
        return await AdminContentService.get_question(db, question_id)

    @staticmethod
    async def submit_question_for_review(
        db: AsyncSession,
        question_id: uuid.UUID,
        actor_id: uuid.UUID | None = None,
        comments: str | None = None,
    ) -> Question:
        from app.modules.admin.question_lifecycle_service import QuestionLifecycleService

        return await QuestionLifecycleService.submit_for_review(db, question_id, actor_id, comments)

    @staticmethod
    async def approve_question(
        db: AsyncSession,
        question_id: uuid.UUID,
        actor_id: uuid.UUID | None = None,
        notes: str | None = None,
    ) -> Question:
        from app.modules.admin.question_lifecycle_service import QuestionLifecycleService

        return await QuestionLifecycleService.approve_question(db, question_id, actor_id, notes)

    @staticmethod
    async def reject_question(
        db: AsyncSession,
        question_id: uuid.UUID,
        actor_id: uuid.UUID | None = None,
        notes: str | None = None,
    ) -> Question:
        from app.modules.admin.question_lifecycle_service import QuestionLifecycleService

        return await QuestionLifecycleService.reject_question(db, question_id, actor_id, notes)

    @staticmethod
    async def revert_question_to_draft(
        db: AsyncSession,
        question_id: uuid.UUID,
        actor_id: uuid.UUID | None = None,
        reason: str | None = None,
    ) -> Question:
        from app.modules.admin.question_lifecycle_service import QuestionLifecycleService

        return await QuestionLifecycleService.revert_to_draft(db, question_id, actor_id, reason)

    @staticmethod
    async def publish_question(
        db: AsyncSession,
        question_id: uuid.UUID,
        actor_id: uuid.UUID | None = None,
        changelog: str | None = None,
    ) -> Question:
        from app.modules.admin.question_lifecycle_service import QuestionLifecycleService

        return await QuestionLifecycleService.publish_question(db, question_id, actor_id, changelog)

    @staticmethod
    async def archive_question(
        db: AsyncSession,
        question_id: uuid.UUID,
        actor_id: uuid.UUID | None = None,
        reason: str | None = None,
    ) -> Question:
        from app.modules.admin.question_lifecycle_service import QuestionLifecycleService

        return await QuestionLifecycleService.archive_question(db, question_id, actor_id, reason)

    @staticmethod
    async def create_draft_version(
        db: AsyncSession,
        question_id: uuid.UUID,
        actor_id: uuid.UUID | None = None,
        changelog: str | None = None,
    ) -> Question:
        from app.modules.admin.question_lifecycle_service import QuestionLifecycleService

        return await QuestionLifecycleService.create_draft_version(
            db, question_id, actor_id, changelog
        )

    @staticmethod
    async def fork_question(
        db: AsyncSession,
        question_id: uuid.UUID,
        actor_id: uuid.UUID | None = None,
        prompt_prefix: str | None = None,
        changelog: str | None = None,
    ) -> Question:
        from app.modules.admin.question_lifecycle_service import QuestionLifecycleService

        return await QuestionLifecycleService.fork_question(
            db, question_id, actor_id, prompt_prefix, changelog
        )

    @staticmethod
    async def fork_new_question_version(
        db: AsyncSession,
        question_id: uuid.UUID,
        actor_id: uuid.UUID | None = None,
    ) -> Question:
        from app.modules.admin.question_lifecycle_service import QuestionLifecycleService

        return await QuestionLifecycleService.create_draft_version(db, question_id, actor_id)

    @staticmethod
    async def list_question_versions(
        db: AsyncSession, question_id: uuid.UUID
    ) -> list[QuestionVersion]:
        from app.modules.admin.question_lifecycle_service import QuestionLifecycleService

        return await QuestionLifecycleService.list_versions(db, question_id)

    @staticmethod
    async def get_question_version(
        db: AsyncSession,
        question_id: uuid.UUID,
        version_num: int,
    ) -> QuestionVersion:
        from app.modules.admin.question_lifecycle_service import QuestionLifecycleService

        return await QuestionLifecycleService.get_version(db, question_id, version_num)

    @staticmethod
    async def get_published_question_version(
        db: AsyncSession,
        question_id: uuid.UUID,
    ) -> QuestionVersion:
        from app.modules.admin.question_lifecycle_service import QuestionLifecycleService

        return await QuestionLifecycleService.get_published_version(db, question_id)

    @staticmethod
    async def get_question_history(
        db: AsyncSession,
        question_id: uuid.UUID,
    ) -> list[AuditEvent]:
        from app.modules.admin.question_lifecycle_service import QuestionLifecycleService

        return await QuestionLifecycleService.get_history(db, question_id)

    # --- Skills Taxonomy ---

    @staticmethod
    async def get_skill_usage(db: AsyncSession, skill_id: uuid.UUID) -> SkillUsageCounts:
        """Aggregate real relational dependencies across all subsystems for a skill."""
        from app.modules.admin.taxonomy_service import TaxonomyService

        usage_map = await TaxonomyService.batch_get_skill_usage(db, [skill_id])
        return usage_map.get(skill_id, SkillUsageCounts())

    @staticmethod
    async def get_metrics_summary(db: AsyncSession) -> AdminSkillMetricsSummary:
        """Compute real global taxonomy metrics, domain distribution, and integrity warnings."""
        # Total root skills
        total_skills_stmt = select(func.count(Skill.id)).where(Skill.parent_id.is_(None))
        total_skills = (await db.scalar(total_skills_stmt)) or 0

        # Total child competencies in canonical skills table
        total_subskills_stmt = select(func.count(Skill.id)).where(
            Skill.parent_id.is_not(None), Skill.is_active.is_(True)
        )
        total_subskills = (await db.scalar(total_subskills_stmt)) or 0

        # Distinct domains
        domains_stmt = select(func.count(func.distinct(Skill.category))).where(
            Skill.parent_id.is_(None), Skill.category.is_not(None)
        )
        domains_count = (await db.scalar(domains_stmt)) or 0

        # Domain breakdown
        breakdown_stmt = (
            select(Skill.category, func.count(Skill.id))
            .where(Skill.parent_id.is_(None))
            .group_by(Skill.category)
        )
        breakdown_rows = (await db.execute(breakdown_stmt)).all()
        domain_breakdown = {
            (r[0].value if hasattr(r[0], "value") else str(r[0])) if r[0] else "unassigned": r[1]
            for r in breakdown_rows
        }

        # Inspect issues/warnings
        issues: list[dict[str, Any]] = []

        # 1. Root skills with 0 subskills
        all_root_stmt = (
            select(Skill).options(selectinload(Skill.subskills)).where(Skill.parent_id.is_(None))
        )
        all_root = (await db.execute(all_root_stmt)).scalars().all()
        for sk in all_root:
            if not sk.subskills or len(sk.subskills) == 0:
                issues.append(
                    {
                        "skill_id": str(sk.id),
                        "skill_code": sk.code,
                        "skill_name": sk.name,
                        "severity": "warning",
                        "message": f"Compétence '{sk.name}' sans sous-compétences définies.",
                    }
                )
            if not sk.description or len(sk.description.strip()) == 0:
                issues.append(
                    {
                        "skill_id": str(sk.id),
                        "skill_code": sk.code,
                        "skill_name": sk.name,
                        "severity": "info",
                        "message": f"Compétence '{sk.name}' sans description pédagogique.",
                    }
                )
            if not sk.is_active:
                issues.append(
                    {
                        "skill_id": str(sk.id),
                        "skill_code": sk.code,
                        "skill_name": sk.name,
                        "severity": "info",
                        "message": f"Compétence '{sk.name}' est actuellement archivée/inactivée.",
                    }
                )

        return AdminSkillMetricsSummary(
            total_skills=total_skills,
            total_subskills=total_subskills,
            domains_count=domains_count,
            domain_breakdown=domain_breakdown,
            taxonomy_warnings_count=len(issues),
            issues=issues,
        )

    @staticmethod
    async def get_skill(db: AsyncSession, skill_id: uuid.UUID) -> tuple[Skill, SkillUsageCounts]:
        """Fetch a single skill with its subskills and relational usage stats."""
        stmt = select(Skill).options(selectinload(Skill.subskills)).where(Skill.id == skill_id)
        skill = (await db.execute(stmt)).scalar_one_or_none()
        if not skill:
            raise AppException(message="Skill not found", code="SKILL_NOT_FOUND", status_code=404)
        usage = await AdminContentService.get_skill_usage(db, skill.id)
        return skill, usage

    @staticmethod
    async def create_skill(
        db: AsyncSession,
        payload: AdminSkillCreate,
        actor_id: uuid.UUID | None = None,
    ) -> tuple[Skill, SkillUsageCounts]:
        """Create skill node with unique code verification and audit logging."""
        existing = (
            await db.execute(select(Skill).where(Skill.code == payload.code))
        ).scalar_one_or_none()
        if existing:
            raise AppException(
                message=f"Skill with code '{payload.code}' already exists",
                code="DUPLICATE_CODE",
                status_code=409,
            )

        from app.modules.admin.enums import SkillDimension
        from app.modules.admin.taxonomy_service import TaxonomyService

        active_version = await TaxonomyService.get_active_version(db)

        dimension = SkillDimension.LANGUAGE
        domain = "general"
        if payload.parent_id:
            parent = await db.get(Skill, payload.parent_id)
            if parent:
                dimension = parent.dimension
                domain = parent.domain
        elif payload.category:
            cat_str = (
                payload.category.value
                if hasattr(payload.category, "value")
                else str(payload.category)
            ).lower()
            if any(k in cat_str for k in ("reasoning", "logic", "inference", "coherence")):
                dimension = SkillDimension.REASONING
            domain = cat_str

        now = datetime.datetime.now(datetime.UTC)
        skill = Skill(
            code=payload.code,
            name=payload.name,
            dimension=dimension,
            domain=domain,
            taxonomy_version_id=active_version.id,
            category=payload.category,
            description=payload.description,
            parent_id=payload.parent_id,
            is_active=payload.is_active,
            created_at=now,
            updated_at=now,
        )
        db.add(skill)
        await db.flush()

        await AuditService.log_event(
            db=db,
            actor_user_id=actor_id,
            action=AuditAction.CREATE,
            entity_type="skill",
            entity_id=skill.id,
            payload={"code": skill.code, "name": skill.name, "category": skill.category},
        )
        usage = await AdminContentService.get_skill_usage(db, skill.id)
        return skill, usage

    @staticmethod
    async def update_skill(
        db: AsyncSession,
        skill_id: uuid.UUID,
        payload: AdminSkillUpdate,
        actor_id: uuid.UUID | None = None,
    ) -> tuple[Skill, SkillUsageCounts]:
        """Update skill attributes with safe code propagation and audit logging."""
        stmt = select(Skill).options(selectinload(Skill.subskills)).where(Skill.id == skill_id)
        skill = (await db.execute(stmt)).scalar_one_or_none()
        if not skill:
            raise AppException(message="Skill not found", code="SKILL_NOT_FOUND", status_code=404)

        if payload.code is not None and payload.code != skill.code:
            existing = (
                await db.execute(select(Skill).where(Skill.code == payload.code))
            ).scalar_one_or_none()
            if existing:
                raise AppException(
                    message=f"Skill code '{payload.code}' is already in use",
                    code="DUPLICATE_CODE",
                    status_code=409,
                )
            skill.code = payload.code

        if payload.name is not None:
            skill.name = payload.name
        if payload.category is not None:
            from app.modules.learning.enums import SkillDomain

            skill.category = SkillDomain(payload.category)
        if payload.description is not None:
            skill.description = payload.description
        if payload.is_active is not None:
            skill.is_active = payload.is_active

        skill.updated_at = datetime.datetime.now(datetime.UTC)
        await db.flush()

        await AuditService.log_event(
            db=db,
            actor_user_id=actor_id,
            action=AuditAction.UPDATE,
            entity_type="skill",
            entity_id=skill.id,
            payload={"code": skill.code, "name": skill.name, "is_active": skill.is_active},
        )
        usage = await AdminContentService.get_skill_usage(db, skill.id)
        return skill, usage

    @staticmethod
    async def delete_skill(
        db: AsyncSession,
        skill_id: uuid.UUID,
        actor_id: uuid.UUID | None = None,
    ) -> None:
        """Safely delete skill only when no foreign key dependencies exist across the platform."""
        stmt = select(Skill).options(selectinload(Skill.subskills)).where(Skill.id == skill_id)
        skill = (await db.execute(stmt)).scalar_one_or_none()
        if not skill:
            raise AppException(message="Skill not found", code="SKILL_NOT_FOUND", status_code=404)

        usage = await AdminContentService.get_skill_usage(db, skill_id)
        if usage.total_dependencies > 0:
            raise AppException(
                message=(
                    f"Impossible de supprimer la compétence '{skill.name}' : {usage.total_dependencies} enregistrements en dépendent "
                    f"({usage.questions} questions, {usage.exercises} exercices, {usage.student_mastery} profils étudiants). "
                    f"Veuillez archiver/désactiver cette compétence à la place."
                ),
                code="SKILL_HAS_DEPENDENCIES",
                status_code=409,
            )

        skill_name = skill.name
        skill_code = skill.code
        await db.delete(skill)
        await db.flush()

        await AuditService.log_event(
            db=db,
            actor_user_id=actor_id,
            action=AuditAction.DELETE,
            entity_type="skill",
            entity_id=skill_id,
            payload={"code": skill_code, "name": skill_name},
        )

    @staticmethod
    async def list_skills(
        db: AsyncSession,
        parent_id: uuid.UUID | None = None,
        q: str | None = None,
        category: str | None = None,
        is_active: bool | None = None,
        has_subskills: bool | None = None,
    ) -> list[tuple[Skill, SkillUsageCounts]]:
        """List skills with subskills and usage metrics, filtering root competencies by default."""
        from app.modules.admin.enums import TaxonomyLifecycleStatus
        from app.modules.admin.models import TaxonomyVersion

        active_version_id = await db.scalar(
            select(TaxonomyVersion.id)
            .where(TaxonomyVersion.status == TaxonomyLifecycleStatus.ACTIVE)
            .order_by(TaxonomyVersion.created_at.desc(), TaxonomyVersion.id)
            .limit(1)
        )
        stmt = select(Skill).options(selectinload(Skill.subskills))
        if active_version_id is not None:
            stmt = stmt.where(Skill.taxonomy_version_id == active_version_id)
        if parent_id is not None:
            stmt = stmt.where(Skill.parent_id == parent_id)
        else:
            # Default to root competencies only
            stmt = stmt.where(Skill.parent_id.is_(None))

        if q and q.strip():
            pat = f"%{q.strip()}%"
            stmt = stmt.where(or_(Skill.name.ilike(pat), Skill.code.ilike(pat)))

        if category and category.strip():
            stmt = stmt.where(Skill.category == category.strip())

        if is_active is not None:
            stmt = stmt.where(Skill.is_active == is_active)

        stmt = stmt.order_by(Skill.name.asc())
        skills = list((await db.execute(stmt)).scalars().all())

        if has_subskills is True:
            skills = [s for s in skills if s.subskills and len(s.subskills) > 0]
        elif has_subskills is False:
            skills = [s for s in skills if not s.subskills or len(s.subskills) == 0]

        if not skills:
            return []

        from app.modules.admin.taxonomy_service import TaxonomyService

        skill_ids = [sk.id for sk in skills]
        usage_map = await TaxonomyService.batch_get_skill_usage(db, skill_ids)
        return [(sk, usage_map.get(sk.id, SkillUsageCounts())) for sk in skills]

    # --- Exercises ---

    @staticmethod
    async def create_exercise(
        db: AsyncSession,
        payload: AdminExerciseCreate,
        actor_id: uuid.UUID | None = None,
    ) -> Exercise:
        """Create drill exercise."""
        now = datetime.datetime.now(datetime.UTC)
        domain_val = getattr(payload, "domain", None) or payload.category
        domain_str = (
            getattr(domain_val, "value", None) if hasattr(domain_val, "value") else str(domain_val)
        )
        ex = Exercise(
            title=payload.title,
            prompt=payload.prompt,
            domain=domain_str,
            category=domain_val,
            level=payload.level,
            difficulty=payload.difficulty,
            question_type=payload.question_type,
            response_type=getattr(payload, "response_type", "single_choice") or "single_choice",
            passage_text=getattr(payload, "passage_text", None),
            media_url=getattr(payload, "media_url", None),
            instructions=payload.instructions,
            explanation=payload.explanation,
            points=payload.points,
            options_payload=payload.options_payload,
            status=payload.status.value,
            version=1,
            is_published=(payload.status == ContentStatus.PUBLISHED),
            created_by_user_id=actor_id,
            updated_by_user_id=actor_id,
            created_at=now,
            updated_at=now,
        )
        db.add(ex)
        await db.flush()

        # Support new skill_tags (canonical) with fallback to legacy skill_ids
        exercise_skill_tags = getattr(payload, "skill_tags", []) or []
        if exercise_skill_tags:
            from app.modules.admin.enums import SkillTagRole
            from app.modules.admin.tagging_service import TaggingValidationEngine

            await TaggingValidationEngine.validate_skill_tags(
                db=db,
                tags=exercise_skill_tags,
                task_type_id=getattr(payload, "task_type_id", None),
            )
            for tag in exercise_skill_tags:
                role_val = getattr(tag, "role", "primary")
                es = ExerciseSkill(
                    exercise_id=ex.id,
                    skill_id=tag.skill_id,
                    subskill_id=getattr(tag, "subskill_id", None),
                    role=SkillTagRole(role_val) if isinstance(role_val, str) else role_val,
                    weight=tag.weight,
                    context=getattr(tag, "context", None),
                )
                db.add(es)
        else:
            # Legacy: plain skill_ids with weight=1.0
            for sk_id in payload.skill_ids:
                es = ExerciseSkill(
                    exercise_id=ex.id,
                    skill_id=sk_id,
                    weight=1.0,
                )
                db.add(es)

        if getattr(payload, "task_type_id", None):
            ex.task_type_id = payload.task_type_id

        await db.flush()

        await AuditService.log_event(
            db=db,
            actor_user_id=actor_id,
            action=AuditAction.CREATE,
            entity_type="exercise",
            entity_id=ex.id,
            payload={
                "title": ex.title,
                "domain": ex.domain,
                "category": ex.category.value
                if hasattr(ex.category, "value")
                else str(ex.category),
                "status": ex.status,
            },
        )
        stmt_load = (
            select(Exercise)
            .where(Exercise.id == ex.id)
            .options(
                selectinload(Exercise.skills).selectinload(ExerciseSkill.skill),
                selectinload(Exercise.skills).selectinload(ExerciseSkill.subskill),
            )
        )
        return (await db.execute(stmt_load)).scalar_one()

    @staticmethod
    async def update_exercise(
        db: AsyncSession,
        exercise_id: uuid.UUID,
        payload: AdminExerciseUpdate,
        actor_id: uuid.UUID | None = None,
    ) -> Exercise:
        stmt = (
            select(Exercise)
            .where(Exercise.id == exercise_id)
            .options(selectinload(Exercise.skills))
        )
        ex = (await db.execute(stmt)).scalar_one_or_none()
        if not ex:
            raise AppException(message="Exercise not found", code="NOT_FOUND", status_code=404)

        if payload.title is not None:
            ex.title = payload.title
        if payload.prompt is not None:
            ex.prompt = payload.prompt
        new_domain = getattr(payload, "domain", None) or payload.category
        if new_domain is not None:
            dom_str = (
                getattr(new_domain, "value", str(new_domain))
                if hasattr(new_domain, "value")
                else str(new_domain)
            )
            ex.domain = dom_str
            ex.category = new_domain
        if payload.level is not None:
            ex.level = payload.level
        if payload.difficulty is not None:
            ex.difficulty = payload.difficulty
        if payload.question_type is not None:
            ex.question_type = payload.question_type
        if payload.response_type is not None:
            ex.response_type = payload.response_type
        if payload.passage_text is not None:
            ex.passage_text = payload.passage_text
        if payload.media_url is not None:
            ex.media_url = payload.media_url
        if payload.instructions is not None:
            ex.instructions = payload.instructions
        if payload.explanation is not None:
            ex.explanation = payload.explanation
        if payload.points is not None:
            ex.points = payload.points
        if payload.options_payload is not None:
            ex.options_payload = payload.options_payload
        if payload.status is not None:
            ex.status = payload.status.value
            ex.is_published = payload.status == ContentStatus.PUBLISHED

        if payload.task_type_id is not None:
            ex.task_type_id = payload.task_type_id

        # Support new skill_tags (canonical) with fallback to legacy skill_ids
        new_skill_tags = getattr(payload, "skill_tags", None)
        if new_skill_tags is not None:
            from app.modules.admin.enums import SkillTagRole
            from app.modules.admin.tagging_service import TaggingValidationEngine

            await TaggingValidationEngine.validate_skill_tags(
                db=db,
                tags=new_skill_tags,
                task_type_id=ex.task_type_id,
            )
            await db.execute(delete(ExerciseSkill).where(ExerciseSkill.exercise_id == exercise_id))
            for tag in new_skill_tags:
                role_val = getattr(tag, "role", "primary")
                db.add(
                    ExerciseSkill(
                        exercise_id=ex.id,
                        skill_id=tag.skill_id,
                        subskill_id=getattr(tag, "subskill_id", None),
                        role=SkillTagRole(role_val) if isinstance(role_val, str) else role_val,
                        weight=tag.weight,
                        context=getattr(tag, "context", None),
                    )
                )
        elif payload.skill_ids is not None:
            # Legacy path
            await db.execute(delete(ExerciseSkill).where(ExerciseSkill.exercise_id == exercise_id))
            for sk_id in payload.skill_ids:
                db.add(ExerciseSkill(exercise_id=ex.id, skill_id=sk_id, weight=1.0))

        ex.updated_by_user_id = actor_id
        ex.updated_at = datetime.datetime.now(datetime.UTC)
        await db.flush()

        await AuditService.log_event(
            db=db,
            actor_user_id=actor_id,
            action=AuditAction.UPDATE,
            entity_type="exercise",
            entity_id=ex.id,
            payload={"title": ex.title, "status": ex.status},
        )
        stmt_load = (
            select(Exercise)
            .where(Exercise.id == ex.id)
            .options(
                selectinload(Exercise.skills).selectinload(ExerciseSkill.skill),
                selectinload(Exercise.skills).selectinload(ExerciseSkill.subskill),
            )
        )
        return (await db.execute(stmt_load)).scalar_one()

    @staticmethod
    async def publish_exercise(
        db: AsyncSession,
        exercise_id: uuid.UUID,
        actor_id: uuid.UUID | None = None,
    ) -> Exercise:
        stmt = select(Exercise).where(Exercise.id == exercise_id)
        ex = (await db.execute(stmt)).scalar_one_or_none()
        if not ex:
            raise AppException(message="Exercise not found", code="NOT_FOUND", status_code=404)

        if not ex.prompt or not ex.prompt.strip():
            raise AppException(
                message="Exercise prompt cannot be empty", code="VALIDATION_FAILED", status_code=422
            )

        resp_type = getattr(ex, "response_type", "single_choice") or "single_choice"
        if resp_type == "single_choice":
            opts = ex.options_payload or []
            if len(opts) < 2:
                raise AppException(
                    message="Single-choice exercise must have at least 2 options to be published",
                    code="VALIDATION_FAILED",
                    status_code=422,
                )
            correct_count = sum(1 for o in opts if bool(o.get("is_correct") or o.get("isCorrect")))
            if correct_count != 1:
                raise AppException(
                    message=f"Single-choice exercise must have exactly one correct answer to be published (found {correct_count})",
                    code="VALIDATION_FAILED",
                    status_code=422,
                )

        # Record immutable snapshot
        cat_str = ex.category.value if hasattr(ex.category, "value") else str(ex.category)
        dom_str = getattr(ex, "domain", None) or cat_str
        ver = ExerciseVersion(
            exercise_id=ex.id,
            version=ex.version,
            title=ex.title,
            instructions=ex.instructions,
            domain=dom_str,
            category=cat_str,
            level=ex.level,
            difficulty=ex.difficulty,
            prompt=ex.prompt,
            response_type=getattr(ex, "response_type", "single_choice"),
            passage_text=getattr(ex, "passage_text", None),
            media_url=getattr(ex, "media_url", None),
            explanation=ex.explanation,
            points=ex.points,
            options_payload=ex.options_payload or [],
            created_by_user_id=actor_id,
            created_at=datetime.datetime.now(datetime.UTC),
        )
        db.add(ver)

        ex.status = ContentStatus.PUBLISHED.value
        ex.is_published = True
        ex.updated_by_user_id = actor_id
        ex.updated_at = datetime.datetime.now(datetime.UTC)
        await db.flush()

        await AuditService.log_event(
            db=db,
            actor_user_id=actor_id,
            action=AuditAction.PUBLISH,
            entity_type="exercise",
            entity_id=ex.id,
            payload={"title": ex.title, "version": ex.version},
        )
        return ex

    @staticmethod
    async def fork_new_exercise_version(
        db: AsyncSession,
        exercise_id: uuid.UUID,
        actor_id: uuid.UUID | None = None,
    ) -> Exercise:
        stmt = select(Exercise).where(Exercise.id == exercise_id)
        ex = (await db.execute(stmt)).scalar_one_or_none()
        if not ex:
            raise AppException(message="Exercise not found", code="NOT_FOUND", status_code=404)

        # 1. Ensure snapshot of current version exists if it was published
        existing_ver = await db.scalar(
            select(ExerciseVersion).where(
                ExerciseVersion.exercise_id == ex.id,
                ExerciseVersion.version == ex.version,
            )
        )
        if not existing_ver and (ex.is_published or ex.status == ContentStatus.PUBLISHED.value):
            f_cat_str = ex.category.value if hasattr(ex.category, "value") else str(ex.category)
            f_dom_str = getattr(ex, "domain", None) or f_cat_str
            ver = ExerciseVersion(
                exercise_id=ex.id,
                version=ex.version,
                title=ex.title,
                instructions=ex.instructions,
                domain=f_dom_str,
                category=f_cat_str,
                level=ex.level,
                difficulty=ex.difficulty,
                prompt=ex.prompt,
                response_type=getattr(ex, "response_type", "single_choice"),
                passage_text=getattr(ex, "passage_text", None),
                media_url=getattr(ex, "media_url", None),
                explanation=ex.explanation,
                points=ex.points,
                options_payload=ex.options_payload or [],
                created_by_user_id=actor_id,
                created_at=datetime.datetime.now(datetime.UTC),
            )
            db.add(ver)

        # 2. Advance version. In accordance with platform publication lifecycle guarantees,
        # drafting/forking a new exercise version does not unpublish the active published version.
        was_published = ex.is_published or ex.status == ContentStatus.PUBLISHED.value
        ex.version += 1
        ex.status = ContentStatus.DRAFT.value
        if was_published:
            ex.is_published = True
        else:
            ex.is_published = False
        ex.updated_by_user_id = actor_id
        ex.updated_at = datetime.datetime.now(datetime.UTC)
        await db.flush()

        await AuditService.log_event(
            db=db,
            actor_user_id=actor_id,
            action="content.fork_version",
            entity_type="exercise",
            entity_id=ex.id,
            payload={"new_version": ex.version, "is_published": ex.is_published},
        )
        return ex

    @staticmethod
    async def list_exercise_versions(
        db: AsyncSession, exercise_id: uuid.UUID
    ) -> list[ExerciseVersion]:
        stmt = (
            select(ExerciseVersion)
            .where(ExerciseVersion.exercise_id == exercise_id)
            .order_by(ExerciseVersion.version.desc())
        )
        return list((await db.execute(stmt)).scalars().all())

    @staticmethod
    async def archive_exercise(
        db: AsyncSession,
        exercise_id: uuid.UUID,
        actor_id: uuid.UUID | None = None,
    ) -> Exercise:
        stmt = (
            select(Exercise)
            .where(Exercise.id == exercise_id)
            .options(
                selectinload(Exercise.skills).selectinload(ExerciseSkill.skill),
                selectinload(Exercise.skills).selectinload(ExerciseSkill.subskill),
            )
        )
        ex = (await db.execute(stmt)).scalar_one_or_none()
        if not ex:
            raise AppException(message="Exercise not found", code="NOT_FOUND", status_code=404)
        ex.status = ContentStatus.ARCHIVED.value
        ex.is_published = False
        ex.updated_by_user_id = actor_id
        ex.updated_at = datetime.datetime.now(datetime.UTC)
        await db.flush()
        await AuditService.log_event(
            db=db,
            actor_user_id=actor_id,
            action="archive",
            entity_type="exercise",
            entity_id=ex.id,
            payload={"status": ex.status},
        )
        return ex

    @staticmethod
    async def list_exercises(
        db: AsyncSession,
        q: str | None = None,
        domain: str | None = None,
        category: str | None = None,
        level: str | None = None,
        status: ContentStatus | None = None,
        skill_id: uuid.UUID | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Exercise], int]:
        stmt = (
            select(Exercise)
            .options(
                selectinload(Exercise.skills).selectinload(ExerciseSkill.skill),
                selectinload(Exercise.skills).selectinload(ExerciseSkill.subskill),
            )
            .order_by(Exercise.created_at.desc())
        )
        if q and q.strip():
            pat = f"%{q.strip()}%"
            stmt = stmt.where(or_(Exercise.title.ilike(pat), Exercise.prompt.ilike(pat)))
        filter_domain = domain or category
        if filter_domain:
            stmt = stmt.where(
                or_(Exercise.domain == filter_domain, Exercise.category == filter_domain)
            )
        if level:
            stmt = stmt.where(Exercise.level == level)
        if status:
            stmt = stmt.where(Exercise.status == status.value)
        if skill_id:
            stmt = stmt.join(Exercise.skills).where(ExerciseSkill.skill_id == skill_id)

        count_stmt = select(func.count(Exercise.id))
        if q and q.strip():
            pat = f"%{q.strip()}%"
            count_stmt = count_stmt.where(
                or_(Exercise.title.ilike(pat), Exercise.prompt.ilike(pat))
            )
        if filter_domain:
            count_stmt = count_stmt.where(
                or_(Exercise.domain == filter_domain, Exercise.category == filter_domain)
            )
        if level:
            count_stmt = count_stmt.where(Exercise.level == level)
        if status:
            count_stmt = count_stmt.where(Exercise.status == status.value)
        if skill_id:
            count_stmt = count_stmt.join(Exercise.skills).where(ExerciseSkill.skill_id == skill_id)

        total = (await db.execute(count_stmt)).scalar() or 0
        paged = stmt.offset((page - 1) * page_size).limit(page_size)
        items = list((await db.execute(paged)).scalars().all())
        return items, total

    # --- Writing Tasks ---

    @staticmethod
    async def create_writing_task(
        db: AsyncSession,
        payload: AdminWritingTaskCreate,
        actor_id: uuid.UUID | None = None,
    ) -> WritingTask:
        """Create TEF writing task prompt."""
        now = datetime.datetime.now(datetime.UTC)
        task = WritingTask(
            title=payload.title,
            task_type=payload.task_type,
            prompt=payload.prompt,
            stimulus_text=payload.stimulus_text,
            min_words=payload.min_words,
            max_words=payload.max_words,
            duration_minutes=payload.duration_minutes,
            target_level=payload.target_level,
            evaluation_criteria=payload.evaluation_criteria,
            status=payload.status.value,
            version=1,
            is_published=(payload.status == ContentStatus.PUBLISHED),
            created_by_user_id=actor_id,
            updated_by_user_id=actor_id,
            created_at=now,
            updated_at=now,
        )
        db.add(task)
        await db.flush()

        await AuditService.log_event(
            db=db,
            actor_user_id=actor_id,
            action=AuditAction.CREATE,
            entity_type="writing_task",
            entity_id=task.id,
            payload={"title": task.title, "type": task.task_type.value, "status": task.status},
        )
        if task.is_published:
            return await AdminContentService.publish_writing_task(db, task.id, actor_id)
        return task

    @staticmethod
    async def update_writing_task(
        db: AsyncSession,
        writing_task_id: uuid.UUID,
        payload: AdminWritingTaskUpdate,
        actor_id: uuid.UUID | None = None,
    ) -> WritingTask:
        stmt = (
            select(WritingTask)
            .where(WritingTask.id == writing_task_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        task = (await db.execute(stmt)).scalar_one_or_none()
        if not task:
            raise AppException(message="Writing task not found", code="NOT_FOUND", status_code=404)

        if payload.model_fields_set - {"status"} and await db.scalar(
            select(WritingTaskVersion.id).where(
                WritingTaskVersion.writing_task_id == task.id,
                WritingTaskVersion.version == task.version,
            )
        ):
            task.version += 1
        if payload.evaluation_criteria is not None:
            task.evaluation_criteria = payload.evaluation_criteria
        if payload.title is not None:
            task.title = payload.title
        if payload.task_type is not None:
            task.task_type = payload.task_type
        if payload.prompt is not None:
            task.prompt = payload.prompt
        if payload.stimulus_text is not None:
            task.stimulus_text = payload.stimulus_text
        if payload.min_words is not None:
            task.min_words = payload.min_words
        if payload.max_words is not None:
            task.max_words = payload.max_words
        if payload.duration_minutes is not None:
            task.duration_minutes = payload.duration_minutes
        if payload.target_level is not None:
            task.target_level = payload.target_level
        if payload.status is not None:
            task.status = payload.status.value
            task.is_published = payload.status == ContentStatus.PUBLISHED

        task.updated_by_user_id = actor_id
        task.updated_at = datetime.datetime.now(datetime.UTC)
        await db.flush()

        await AuditService.log_event(
            db=db,
            actor_user_id=actor_id,
            action=AuditAction.UPDATE,
            entity_type="writing_task",
            entity_id=task.id,
            payload={"title": task.title, "status": task.status},
        )
        if task.is_published:
            return await AdminContentService.publish_writing_task(db, task.id, actor_id)
        return task

    @staticmethod
    async def publish_writing_task(
        db: AsyncSession,
        writing_task_id: uuid.UUID,
        actor_id: uuid.UUID | None = None,
    ) -> WritingTask:
        stmt = (
            select(WritingTask)
            .where(WritingTask.id == writing_task_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        task = (await db.execute(stmt)).scalar_one_or_none()
        if not task:
            raise AppException(message="Writing task not found", code="NOT_FOUND", status_code=404)

        if not task.prompt or not task.prompt.strip():
            raise AppException(
                message="Prompt cannot be empty", code="VALIDATION_FAILED", status_code=422
            )
        if task.min_words <= 0 or task.max_words < task.min_words:
            raise AppException(
                message="Invalid word count constraints", code="VALIDATION_FAILED", status_code=422
            )

        from app.modules.assessments.enums import CEFRLevel
        from app.modules.writing.service import WritingService

        if task.target_level not in CEFRLevel:
            raise AppException(
                "Invalid writing target level",
                "PUBLISHED_METADATA_INVALID",
                422,
                details={"issues": ["target_level: choose A1 through C2"]},
            )
        await WritingService.pin_task_version(db, task, actor_id=actor_id)

        task.status = ContentStatus.PUBLISHED.value
        task.is_published = True
        task.updated_by_user_id = actor_id
        task.updated_at = datetime.datetime.now(datetime.UTC)
        await db.flush()

        await AuditService.log_event(
            db=db,
            actor_user_id=actor_id,
            action=AuditAction.PUBLISH,
            entity_type="writing_task",
            entity_id=task.id,
            payload={"title": task.title, "version": task.version},
        )
        return task

    @staticmethod
    async def fork_new_writing_task_version(
        db: AsyncSession,
        writing_task_id: uuid.UUID,
        actor_id: uuid.UUID | None = None,
    ) -> WritingTask:
        stmt = (
            select(WritingTask)
            .where(WritingTask.id == writing_task_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        task = (await db.execute(stmt)).scalar_one_or_none()
        if not task:
            raise AppException(message="Writing task not found", code="NOT_FOUND", status_code=404)

        task.version += 1
        task.status = ContentStatus.DRAFT.value
        task.is_published = False
        task.updated_by_user_id = actor_id
        task.updated_at = datetime.datetime.now(datetime.UTC)
        await db.flush()

        await AuditService.log_event(
            db=db,
            actor_user_id=actor_id,
            action="content.fork_version",
            entity_type="writing_task",
            entity_id=task.id,
            payload={"new_version": task.version},
        )
        return task

    @staticmethod
    async def list_writing_task_versions(
        db: AsyncSession, writing_task_id: uuid.UUID
    ) -> list[WritingTaskVersion]:
        stmt = (
            select(WritingTaskVersion)
            .where(WritingTaskVersion.writing_task_id == writing_task_id)
            .order_by(WritingTaskVersion.version.desc())
        )
        return list((await db.execute(stmt)).scalars().all())

    @staticmethod
    async def list_writing_tasks(
        db: AsyncSession,
        level: str | None = None,
        status: ContentStatus | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[WritingTask], int]:
        stmt = select(WritingTask).order_by(WritingTask.created_at.desc())
        if level:
            stmt = stmt.where(WritingTask.target_level == level)
        if status:
            stmt = stmt.where(WritingTask.status == status.value)

        count_stmt = select(func.count(WritingTask.id))
        if level:
            count_stmt = count_stmt.where(WritingTask.target_level == level)
        if status:
            count_stmt = count_stmt.where(WritingTask.status == status.value)

        total = (await db.execute(count_stmt)).scalar() or 0
        paged = stmt.offset((page - 1) * page_size).limit(page_size)
        items = list((await db.execute(paged)).scalars().all())
        return items, total

    # --- Content Review Workflow ---

    @staticmethod
    async def submit_for_review(
        db: AsyncSession,
        entity_type: str,
        entity_id: uuid.UUID,
        comments: str | None = None,
        actor_id: uuid.UUID | None = None,
    ) -> ContentReview:
        """Submit draft content for editorial peer review."""
        version = 1

        if entity_type == "assessment":
            asmt = (
                await db.execute(select(Assessment).where(Assessment.id == entity_id))
            ).scalar_one_or_none()
            if not asmt:
                raise AppException(
                    message="Assessment not found", code="NOT_FOUND", status_code=404
                )
            asmt.status = ContentStatus.IN_REVIEW.value
            version = asmt.version
        elif entity_type == "exercise":
            ex = (
                await db.execute(select(Exercise).where(Exercise.id == entity_id))
            ).scalar_one_or_none()
            if not ex:
                raise AppException(message="Exercise not found", code="NOT_FOUND", status_code=404)
            ex.status = ContentStatus.IN_REVIEW.value
            version = ex.version
        elif entity_type == "writing_task":
            wt = (
                await db.execute(select(WritingTask).where(WritingTask.id == entity_id))
            ).scalar_one_or_none()
            if not wt:
                raise AppException(
                    message="Writing task not found", code="NOT_FOUND", status_code=404
                )
            wt.status = ContentStatus.IN_REVIEW.value
            version = wt.version
        elif entity_type == "question":
            from app.modules.admin.question_lifecycle_service import QuestionLifecycleService

            q = await QuestionLifecycleService.submit_for_review(db, entity_id, actor_id, comments)
            version = q.version
        else:
            raise AppException(
                message=f"Unsupported entity type for review: {entity_type}",
                code="INVALID_TYPE",
                status_code=400,
            )

        now = datetime.datetime.now(datetime.UTC)
        review = ContentReview(
            entity_type=entity_type,
            entity_id=entity_id,
            version=version,
            status=ReviewStatus.PENDING.value,
            comments=comments,
            created_at=now,
            updated_at=now,
        )
        db.add(review)
        await db.flush()

        await AuditService.log_event(
            db=db,
            actor_user_id=actor_id,
            action="content.review_submitted",
            entity_type=entity_type,
            entity_id=entity_id,
            payload={"version": version, "comments": comments},
        )
        return review

    @staticmethod
    async def review_decision(
        db: AsyncSession,
        review_id: uuid.UUID,
        decision: ContentReviewDecision,
        reviewer_id: uuid.UUID | None = None,
    ) -> ContentReview:
        """Approve or reject content in review."""
        stmt = select(ContentReview).where(ContentReview.id == review_id)
        rev = (await db.execute(stmt)).scalar_one_or_none()
        if not rev:
            raise AppException(
                message="Content review not found", code="NOT_FOUND", status_code=404
            )

        rev.status = decision.status.value
        rev.reviewer_id = reviewer_id
        if decision.comments:
            rev.comments = decision.comments
        rev.updated_at = datetime.datetime.now(datetime.UTC)

        # Update entity status accordingly
        target_status = (
            ContentStatus.PUBLISHED.value
            if decision.status == ReviewStatus.APPROVED
            else ContentStatus.DRAFT.value
        )

        if rev.entity_type == "assessment":
            asmt = (
                await db.execute(select(Assessment).where(Assessment.id == rev.entity_id))
            ).scalar_one_or_none()
            if asmt:
                if decision.status == ReviewStatus.APPROVED:
                    await AdminContentService.publish_assessment(db, asmt.id, reviewer_id)
                else:
                    asmt.status = target_status
                    asmt.updated_at = datetime.datetime.now(datetime.UTC)
        elif rev.entity_type == "exercise":
            ex = (
                await db.execute(select(Exercise).where(Exercise.id == rev.entity_id))
            ).scalar_one_or_none()
            if ex:
                if decision.status == ReviewStatus.APPROVED:
                    await AdminContentService.publish_exercise(db, ex.id, reviewer_id)
                else:
                    ex.status = target_status
                    ex.updated_at = datetime.datetime.now(datetime.UTC)
        elif rev.entity_type == "writing_task":
            wt = (
                await db.execute(select(WritingTask).where(WritingTask.id == rev.entity_id))
            ).scalar_one_or_none()
            if wt:
                if decision.status == ReviewStatus.APPROVED:
                    await AdminContentService.publish_writing_task(db, wt.id, reviewer_id)
                else:
                    wt.status = target_status
                    wt.updated_at = datetime.datetime.now(datetime.UTC)
        elif rev.entity_type == "question":
            from app.modules.admin.question_lifecycle_service import QuestionLifecycleService

            if decision.status == ReviewStatus.APPROVED:
                await QuestionLifecycleService.approve_question(
                    db, rev.entity_id, reviewer_id, notes=decision.comments
                )
            else:
                await QuestionLifecycleService.reject_question(
                    db, rev.entity_id, reviewer_id, notes=decision.comments
                )

        await db.flush()

        await AuditService.log_event(
            db=db,
            actor_user_id=reviewer_id,
            action="content.reviewed",
            entity_type=rev.entity_type,
            entity_id=rev.entity_id,
            payload={"decision": decision.status.value, "comments": decision.comments},
        )
        return rev

    @staticmethod
    async def list_reviews(
        db: AsyncSession,
        status_filter: str | None = None,
        entity_type: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[ContentReview], int]:
        stmt = select(ContentReview).order_by(ContentReview.created_at.desc())
        if status_filter:
            stmt = stmt.where(ContentReview.status == status_filter)
        if entity_type:
            stmt = stmt.where(ContentReview.entity_type == entity_type)

        count_stmt = select(func.count(ContentReview.id))
        if status_filter:
            count_stmt = count_stmt.where(ContentReview.status == status_filter)
        if entity_type:
            count_stmt = count_stmt.where(ContentReview.entity_type == entity_type)

        total = (await db.execute(count_stmt)).scalar() or 0
        paged = stmt.offset((page - 1) * page_size).limit(page_size)
        items = list((await db.execute(paged)).scalars().all())
        return items, total

    # --- User Management & Role Changes ---

    @staticmethod
    async def update_user_role(
        db: AsyncSession,
        target_user_id: uuid.UUID,
        new_role: UserRole,
        actor_id: uuid.UUID | None = None,
    ) -> User:
        """Change user role with mandatory security audit trail."""
        stmt = select(User).where(User.id == target_user_id)
        user = (await db.execute(stmt)).scalar_one_or_none()
        if not user:
            raise AppException(message="User not found", code="NOT_FOUND", status_code=404)

        old_role = user.role
        user.role = new_role
        user.updated_at = datetime.datetime.now(datetime.UTC)
        await db.flush()

        await AuditService.log_event(
            db=db,
            actor_user_id=actor_id,
            action=AuditAction.ROLE_CHANGE,
            entity_type="user",
            entity_id=user.id,
            payload={"old_role": old_role.value, "new_role": new_role.value},
        )
        return user
