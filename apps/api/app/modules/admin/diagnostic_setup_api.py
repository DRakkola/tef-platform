"""Admin-only configuration and publication of the reading diagnostic."""

import uuid

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.modules.admin.diagnostic_setup import (
    DiagnosticSetupResponse,
    DiagnosticSetupWrite,
    PublishDiagnosticRequest,
    diagnostic_setup,
    publish_diagnostic,
    save_diagnostic_draft,
    unpublish_diagnostic,
)
from app.modules.auth.dependencies import require_role, verify_csrf_if_cookie
from app.modules.users.models import User, UserRole

router = APIRouter(prefix="/admin/diagnostic", tags=["Admin Diagnostic Setup"])


@router.get("", response_model=DiagnosticSetupResponse)
async def get_setup(
    db: AsyncSession = Depends(get_db), _: User = Depends(require_role(UserRole.ADMIN))
):
    return await diagnostic_setup(db)


@router.put("/draft", response_model=DiagnosticSetupResponse)
async def save_draft(
    request: Request,
    payload: DiagnosticSetupWrite,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_role(UserRole.ADMIN)),
):
    await verify_csrf_if_cookie(request)
    return await save_diagnostic_draft(db, payload, admin.id)


@router.post("/{draft_id}/publish", response_model=DiagnosticSetupResponse)
async def publish(
    request: Request,
    draft_id: uuid.UUID,
    payload: PublishDiagnosticRequest,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_role(UserRole.ADMIN)),
):
    await verify_csrf_if_cookie(request)
    return await publish_diagnostic(db, draft_id, payload.expected_updated_at, admin.id)


@router.post("/{assessment_id}/unpublish", response_model=DiagnosticSetupResponse)
async def unpublish(
    request: Request,
    assessment_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_role(UserRole.ADMIN)),
):
    await verify_csrf_if_cookie(request)
    return await unpublish_diagnostic(db, assessment_id, admin.id)
