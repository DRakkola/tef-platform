"""Request-scoped actor resolution for the public diagnostic flow.

The public diagnostic is reachable by an authenticated user or by an anonymous
guest session. Ownership is always derived server-side from the HttpOnly guest
cookie; clients never send a guest identifier in the request body.
"""

from __future__ import annotations

import datetime
import uuid
from dataclasses import dataclass

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import AppException
from app.modules.assessments.models import GuestSession
from app.modules.auth.dependencies import get_current_user, security_bearer
from app.modules.users.models import User, UserRole

GUEST_SESSION_COOKIE = "guest_session"


@dataclass(frozen=True, slots=True)
class AssessmentActor:
    """The authenticated user or anonymous guest session behind a request."""

    user: User | None = None
    guest_session: GuestSession | None = None

    @property
    def user_id(self) -> uuid.UUID | None:
        return self.user.id if self.user is not None else None

    @property
    def guest_session_id(self) -> uuid.UUID | None:
        return self.guest_session.id if self.guest_session is not None else None

    @property
    def is_authenticated(self) -> bool:
        return self.user is not None

    @property
    def is_admin(self) -> bool:
        return self.user is not None and self.user.role == UserRole.ADMIN

    def owner_kwargs(self) -> dict[str, uuid.UUID | None]:
        """Keyword arguments accepted by the assessment ownership checks."""
        return {
            "user_id": self.user_id,
            "guest_session_id": self.guest_session_id,
        }


def _as_utc(value: datetime.datetime) -> datetime.datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=datetime.UTC)
    return value


async def get_assessment_actor(
    request: Request,
    auth: HTTPAuthorizationCredentials | None = Depends(security_bearer),
    db: AsyncSession = Depends(get_db),
) -> AssessmentActor:
    """Resolve an authenticated user first, otherwise a valid guest session.

    An invalid or missing guest session produces a 401 with a stable error code
    so the public client can bootstrap a new session without guessing whether
    the failure was authorization or absence of a session.
    """
    has_user_credentials = bool(auth and auth.credentials) or "access_token" in request.cookies
    if has_user_credentials:
        user = await get_current_user(request=request, auth=auth, db=db)
        return AssessmentActor(user=user)

    raw_session_id = request.cookies.get(GUEST_SESSION_COOKIE)
    if not raw_session_id:
        raise AppException(
            message="A guest session is required to start the public diagnostic",
            code="GUEST_SESSION_REQUIRED",
            status_code=401,
        )

    try:
        guest_session_id = uuid.UUID(raw_session_id)
    except ValueError as exc:
        raise AppException(
            message="Guest session is invalid",
            code="GUEST_SESSION_INVALID",
            status_code=401,
        ) from exc

    guest_session = await db.get(GuestSession, guest_session_id)
    if guest_session is None:
        raise AppException(
            message="Guest session is invalid",
            code="GUEST_SESSION_INVALID",
            status_code=401,
        )

    if _as_utc(guest_session.expires_at) <= datetime.datetime.now(datetime.UTC):
        raise AppException(
            message="Guest session has expired. Please start a new diagnostic.",
            code="GUEST_SESSION_EXPIRED",
            status_code=401,
        )

    return AssessmentActor(guest_session=guest_session)


async def get_optional_assessment_actor(
    request: Request,
    auth: HTTPAuthorizationCredentials | None = Depends(security_bearer),
    db: AsyncSession = Depends(get_db),
) -> AssessmentActor:
    """Public overview can be read before a guest session is established."""
    try:
        return await get_assessment_actor(request, auth, db)
    except AppException as exc:
        if exc.code in {"GUEST_SESSION_REQUIRED", "GUEST_SESSION_INVALID", "GUEST_SESSION_EXPIRED"}:
            return AssessmentActor()
        raise
