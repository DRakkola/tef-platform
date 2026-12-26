"""Protected assessment-management resources, including paginated learner tracking."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.modules.admin import assessment_management as management
from app.modules.admin.assessment_schemas import (
    AssessmentPage,
    AssessmentRow,
    AssessmentSettings,
    AttemptTrackingPage,
    BankQuestionPage,
    QuestionSelection,
    SectionPage,
    SectionSettings,
    VersionPage,
)
from app.modules.admin.enums import ContentStatus
from app.modules.admin.schemas import PublishValidationResponse
from app.modules.admin.service import AdminContentService, PublishingValidationEngine
from app.modules.assessments.enums import AssessmentType, AttemptStatus
from app.modules.assessments.template_config import TemplateConfig
from app.modules.auth.dependencies import require_role, verify_csrf_if_cookie
from app.modules.users.models import User, UserRole

router = APIRouter(
    prefix="/admin/assessments",
    tags=["Admin Assessment Management"],
    dependencies=[Depends(verify_csrf_if_cookie)],
)
DB = Annotated[AsyncSession, Depends(get_db)]
Admin = Annotated[User, Depends(require_role(UserRole.ADMIN))]
Page = Annotated[int, Query(ge=1, le=1000000)]
Size = Annotated[int, Query(ge=1, le=100)]


class MoveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    direction: Literal["up", "down"]


class SavedSection(BaseModel):
    id: uuid.UUID
    order_index: int


@router.get("", response_model=AssessmentPage)
async def list_assessments(
    db: DB,
    admin: Admin,
    q: str | None = Query(None, max_length=200),
    status: ContentStatus | None = None,
    assessment_type: AssessmentType | None = None,
    page: Page = 1,
    page_size: Size = 20,
):
    return await management.list_assessments(
        db, q=q, status=status, assessment_type=assessment_type, page=page, page_size=page_size
    )


@router.post("", response_model=AssessmentRow, status_code=201)
async def create(payload: AssessmentSettings, db: DB, admin: Admin):
    return await management.create(db, payload, admin.id)


@router.get("/{assessment_id}", response_model=AssessmentRow)
async def detail(assessment_id: uuid.UUID, db: DB, admin: Admin):
    return await management.detail(db, assessment_id)


@router.put("/{assessment_id}", response_model=AssessmentRow)
async def update(assessment_id: uuid.UUID, payload: AssessmentSettings, db: DB, admin: Admin):
    return await management.update(db, assessment_id, payload, admin.id)


@router.put("/{assessment_id}/template", response_model=AssessmentRow)
async def configure_template(
    assessment_id: uuid.UUID, payload: TemplateConfig, db: DB, admin: Admin
):
    from app.core.exceptions import AppException
    from app.modules.assessments.template_service import check_template

    row = await management.definition(db, assessment_id, edit=True)
    if (await management.detail(db, assessment_id)).section_count and not row.template_config:
        raise AppException("Créez un brouillon sans sections fixes.", "FIXED_SECTIONS_PRESENT", 409)
    check_template(row, payload)
    row.template_config = payload.model_dump(mode="json")
    await management.changed(db, row, admin.id, "assessment.template", row.template_config)
    return await management.detail(db, assessment_id)


@router.post("/{assessment_id}/validate", response_model=PublishValidationResponse)
async def validate(assessment_id: uuid.UUID, db: DB, admin: Admin):
    await management.definition(db, assessment_id)
    valid, errors, warnings = await PublishingValidationEngine.validate_assessment(
        db, assessment_id
    )
    return PublishValidationResponse(is_valid=valid, errors=errors, warnings=warnings)


@router.post("/{assessment_id}/publish", response_model=AssessmentRow)
async def publish(assessment_id: uuid.UUID, db: DB, admin: Admin):
    await management.definition(db, assessment_id)
    await AdminContentService.publish_assessment(db, assessment_id, admin.id)
    return await management.detail(db, assessment_id)


@router.post("/{assessment_id}/archive", response_model=AssessmentRow)
async def archive(assessment_id: uuid.UUID, db: DB, admin: Admin):
    await management.definition(db, assessment_id)
    await AdminContentService.transition_assessment_lifecycle(
        db, assessment_id, ContentStatus.ARCHIVED, admin.id
    )
    return await management.detail(db, assessment_id)


@router.post("/{assessment_id}/review", response_model=AssessmentRow)
async def submit_review(assessment_id: uuid.UUID, db: DB, admin: Admin):
    row = await management.definition(db, assessment_id, edit=True)
    valid, errors, _ = await PublishingValidationEngine.validate_assessment(db, assessment_id)
    if not valid:
        from app.core.exceptions import AppException

        raise AppException(
            "Corrigez les erreurs de validation avant la révision.",
            "PUBLISHING_VALIDATION_FAILED",
            422,
            details=[{"errors": [e.model_dump() for e in errors]}],
        )
    await AdminContentService.submit_for_review(db, "assessment", assessment_id, actor_id=admin.id)
    row.updated_at = management.utc_now()
    row.updated_by_user_id = admin.id
    await db.flush()
    return await management.detail(db, assessment_id)


@router.post("/{assessment_id}/fork", response_model=AssessmentRow, status_code=201)
async def fork(assessment_id: uuid.UUID, db: DB, admin: Admin):
    clone = await management.clone_definition(db, assessment_id, admin.id)
    return await management.detail(db, clone.id)


@router.get("/{assessment_id}/sections", response_model=SectionPage)
async def sections(
    assessment_id: uuid.UUID, db: DB, admin: Admin, page: Page = 1, page_size: Size = 20
):
    return await management.list_sections(db, assessment_id, page=page, page_size=page_size)


@router.post("/{assessment_id}/sections", response_model=SavedSection, status_code=201)
async def add_section(assessment_id: uuid.UUID, payload: SectionSettings, db: DB, admin: Admin):
    section_id = await management.save_section(db, assessment_id, payload, admin.id)
    _, section = await management.section_record(db, assessment_id, section_id)
    return SavedSection(id=section_id, order_index=section.order_index)


@router.put("/{assessment_id}/sections/{section_id}", response_model=SavedSection)
async def edit_section(
    assessment_id: uuid.UUID, section_id: uuid.UUID, payload: SectionSettings, db: DB, admin: Admin
):
    await management.save_section(db, assessment_id, payload, admin.id, section_id)
    _, section = await management.section_record(db, assessment_id, section_id)
    return SavedSection(id=section_id, order_index=section.order_index)


@router.delete("/{assessment_id}/sections/{section_id}", status_code=204)
async def delete_section(assessment_id: uuid.UUID, section_id: uuid.UUID, db: DB, admin: Admin):
    await management.remove_section(db, assessment_id, section_id, admin.id)
    return Response(status_code=204)


@router.post("/{assessment_id}/sections/{section_id}/move", status_code=204)
async def move_section(
    assessment_id: uuid.UUID, section_id: uuid.UUID, payload: MoveRequest, db: DB, admin: Admin
):
    await management.move_item(db, assessment_id, section_id, payload.direction, admin.id)
    return Response(status_code=204)


@router.get("/{assessment_id}/bank", response_model=BankQuestionPage)
async def bank(
    assessment_id: uuid.UUID,
    db: DB,
    admin: Admin,
    q: str | None = Query(None, max_length=200),
    modality: Literal["reading", "listening"] | None = None,
    page: Page = 1,
    page_size: Size = 20,
):
    return await management.bank_questions(
        db, assessment_id, q=q, modality=modality, page=page, page_size=page_size
    )


@router.get("/{assessment_id}/sections/{section_id}/questions", response_model=BankQuestionPage)
async def questions(
    assessment_id: uuid.UUID,
    section_id: uuid.UUID,
    db: DB,
    admin: Admin,
    page: Page = 1,
    page_size: Size = 20,
):
    return await management.section_questions(
        db, assessment_id, section_id, page=page, page_size=page_size
    )


@router.post("/{assessment_id}/sections/{section_id}/questions", status_code=204)
async def attach(
    assessment_id: uuid.UUID,
    section_id: uuid.UUID,
    payload: QuestionSelection,
    db: DB,
    admin: Admin,
):
    await management.attach_questions(db, assessment_id, section_id, payload.question_ids, admin.id)
    return Response(status_code=204)


@router.delete("/{assessment_id}/sections/{section_id}/questions/{question_id}", status_code=204)
async def detach(
    assessment_id: uuid.UUID, section_id: uuid.UUID, question_id: uuid.UUID, db: DB, admin: Admin
):
    await management.remove_question(db, assessment_id, section_id, question_id, admin.id)
    return Response(status_code=204)


@router.post("/{assessment_id}/sections/{section_id}/questions/{question_id}/move", status_code=204)
async def move_question(
    assessment_id: uuid.UUID,
    section_id: uuid.UUID,
    question_id: uuid.UUID,
    payload: MoveRequest,
    db: DB,
    admin: Admin,
):
    await management.move_item(
        db, assessment_id, question_id, payload.direction, admin.id, section_id
    )
    return Response(status_code=204)


@router.get("/{assessment_id}/attempts", response_model=AttemptTrackingPage)
async def attempts(
    assessment_id: uuid.UUID,
    db: DB,
    admin: Admin,
    q: str | None = Query(None, max_length=200),
    status: AttemptStatus | None = None,
    page: Page = 1,
    page_size: Size = 20,
):
    return await management.tracking(
        db, assessment_id, q=q, status=status, page=page, page_size=page_size
    )


@router.get("/{assessment_id}/versions", response_model=VersionPage)
async def versions(
    assessment_id: uuid.UUID, db: DB, admin: Admin, page: Page = 1, page_size: Size = 20
):
    return await management.versions(db, assessment_id, page=page, page_size=page_size)
