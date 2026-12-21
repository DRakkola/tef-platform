"""Review, draft, and publish the public reading diagnostic without changing the bank."""

import datetime
import uuid

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppException
from app.modules.admin.enums import ContentStatus
from app.modules.admin.schemas import AdminAssessmentCreate, AdminAssessmentUpdate
from app.modules.admin.service import AdminContentService
from app.modules.assessments.diagnostic_policy import (
    MAX_DIAGNOSTIC_ATTEMPTS,
    RESUME_HOURS,
    as_utc,
    lock_diagnostic_publication,
)
from app.modules.assessments.diagnostic_readiness import (
    DiagnosticBankReadiness,
    diagnostic_bank_readiness,
)
from app.modules.assessments.enums import AssessmentType, NavigationPolicy, ScoringPolicy
from app.modules.assessments.models import Assessment, Attempt
from app.modules.assessments.schemas import AdaptiveDiagnosticConfig


class DiagnosticSetupWrite(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(default="Votre premier diagnostic de lecture", min_length=1, max_length=255)
    description: str = Field(
        default="10 à 15 questions adaptatives, sans chronomètre. Profil préliminaire en compréhension écrite.",
        max_length=2000,
    )
    min_items: int = Field(default=10, ge=10, le=15)
    max_items: int = Field(default=15, ge=10, le=15)

    @model_validator(mode="after")
    def ordered_limits(self):
        if self.min_items > self.max_items:
            raise ValueError("Le minimum de questions ne peut pas dépasser le maximum.")
        return self

    def adaptive_config(self) -> AdaptiveDiagnosticConfig:
        return AdaptiveDiagnosticConfig(min_items=self.min_items, max_items=self.max_items)


class DiagnosticDefinitionResponse(BaseModel):
    id: uuid.UUID
    title: str
    description: str | None
    status: str
    is_published: bool
    updated_at: datetime.datetime
    adaptive_config: AdaptiveDiagnosticConfig

    @classmethod
    def from_record(cls, row: Assessment):
        return cls(
            id=row.id,
            title=row.title,
            description=row.description,
            status=row.status,
            is_published=row.is_published,
            updated_at=as_utc(row.updated_at),
            adaptive_config=AdaptiveDiagnosticConfig.from_assessment(row.adaptive_config),
        )


class DiagnosticSetupResponse(BaseModel):
    published: DiagnosticDefinitionResponse | None
    draft: DiagnosticDefinitionResponse | None
    bank: DiagnosticBankReadiness
    defaults: DiagnosticSetupWrite = Field(default_factory=DiagnosticSetupWrite)
    resume_window_hours: int = RESUME_HOURS
    max_completed_attempts: int = MAX_DIAGNOSTIC_ATTEMPTS


class PublishDiagnosticRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_updated_at: datetime.datetime


def diagnostic_definitions():
    return select(Assessment).where(
        Assessment.is_diagnostic.is_(True), Assessment.assessment_type == AssessmentType.READING
    )


async def current_published(db: AsyncSession) -> Assessment | None:
    return await db.scalar(
        diagnostic_definitions()
        .where(Assessment.is_published.is_(True))
        .order_by(Assessment.created_at.desc())
        .limit(1)
    )


async def current_draft(db: AsyncSession) -> Assessment | None:
    has_attempts = select(Attempt.id).where(Attempt.assessment_id == Assessment.id).exists()
    return await db.scalar(
        diagnostic_definitions()
        .where(
            Assessment.status == ContentStatus.DRAFT.value,
            Assessment.is_published.is_(False),
            ~has_attempts,
        )
        .order_by(Assessment.updated_at.desc())
        .limit(1)
    )


async def diagnostic_setup(db: AsyncSession) -> DiagnosticSetupResponse:
    published = await current_published(db)
    draft = await current_draft(db)
    selected = draft or published
    if selected is None:
        selected = await db.scalar(
            diagnostic_definitions().order_by(Assessment.updated_at.desc()).limit(1)
        )
    config = AdaptiveDiagnosticConfig.from_assessment(
        selected.adaptive_config if selected else None
    )
    defaults = DiagnosticSetupWrite()
    if selected is not None:
        defaults.title = selected.title.strip() or defaults.title
        defaults.description = (selected.description or "")[:2000]
        if 10 <= config.min_items <= config.max_items <= 15:
            defaults.min_items = config.min_items
            defaults.max_items = config.max_items
    return DiagnosticSetupResponse(
        published=DiagnosticDefinitionResponse.from_record(published) if published else None,
        draft=DiagnosticDefinitionResponse.from_record(draft) if draft else None,
        bank=await diagnostic_bank_readiness(db, config),
        defaults=defaults,
    )


async def save_diagnostic_draft(
    db: AsyncSession, payload: DiagnosticSetupWrite, actor_id: uuid.UUID
) -> DiagnosticSetupResponse:
    await lock_diagnostic_publication(db)
    draft = await current_draft(db)
    if draft is None:
        await AdminContentService.create_assessment(
            db,
            AdminAssessmentCreate(
                title=payload.title,
                description=payload.description,
                assessment_type=AssessmentType.READING,
                duration_seconds=RESUME_HOURS * 3600,
                navigation_policy=NavigationPolicy.LINEAR,
                scoring_policy=ScoringPolicy.STANDARD_POINTS,
                max_attempts=None,
                pass_percentage=None,
                status=ContentStatus.DRAFT,
                is_diagnostic=True,
                adaptive_config=payload.adaptive_config(),
            ),
            actor_id=actor_id,
        )
    else:
        await AdminContentService.update_assessment(
            db,
            draft.id,
            AdminAssessmentUpdate(
                title=payload.title,
                description=payload.description,
                adaptive_config=payload.adaptive_config(),
            ),
            actor_id=actor_id,
        )
    return await diagnostic_setup(db)


async def publish_diagnostic(
    db: AsyncSession,
    draft_id: uuid.UUID,
    expected_updated_at: datetime.datetime,
    actor_id: uuid.UUID,
) -> DiagnosticSetupResponse:
    await lock_diagnostic_publication(db)
    draft = await current_draft(db)
    if draft is None or draft.id != draft_id:
        raise AppException(
            "Ce brouillon n’est plus disponible. Rechargez la configuration.",
            "DIAGNOSTIC_DRAFT_CHANGED",
            409,
        )
    if as_utc(draft.updated_at) != as_utc(expected_updated_at):
        raise AppException(
            "Le brouillon a été modifié. Relisez ses paramètres avant de publier.",
            "DIAGNOSTIC_DRAFT_CHANGED",
            409,
        )
    await AdminContentService.publish_assessment(db, draft.id, actor_id=actor_id)
    previous = list(
        (
            await db.scalars(
                diagnostic_definitions().where(
                    Assessment.is_published.is_(True), Assessment.id != draft.id
                )
            )
        ).all()
    )
    for row in previous:
        await AdminContentService.transition_assessment_lifecycle(
            db, row.id, ContentStatus.ARCHIVED, actor_id=actor_id
        )
    return await diagnostic_setup(db)


async def unpublish_diagnostic(
    db: AsyncSession, assessment_id: uuid.UUID, actor_id: uuid.UUID
) -> DiagnosticSetupResponse:
    await lock_diagnostic_publication(db)
    published = await current_published(db)
    if published is None or published.id != assessment_id:
        raise AppException(
            "La publication a changé. Rechargez la configuration.",
            "DIAGNOSTIC_PUBLICATION_CHANGED",
            409,
        )
    rows = list(
        (await db.scalars(diagnostic_definitions().where(Assessment.is_published.is_(True)))).all()
    )
    for row in rows:
        await AdminContentService.transition_assessment_lifecycle(
            db, row.id, ContentStatus.ARCHIVED, actor_id=actor_id
        )
    return await diagnostic_setup(db)
