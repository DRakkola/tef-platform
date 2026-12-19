"""Provider signup must preserve verification and native refresh-session rules."""

import uuid
from unittest.mock import AsyncMock

import httpx
import pytest
from sqlalchemy import func, select

from app.core.config import settings
from app.modules.auth.models import AuthRefreshSession
from app.modules.auth.schemas import LoginRequest, RegisterRequest, VerificationRequiredResponse
from app.modules.auth.service import AuthService
from app.modules.users.models import UserRole


@pytest.mark.asyncio
async def test_provider_signup_waits_for_verification_without_admin_confirmation(
    db_session, monkeypatch
):
    requests = []

    class Provider:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, **kwargs):
            requests.append((url, kwargs))
            return httpx.Response(200, json={"id": str(uuid.uuid4()), "email_confirmed_at": None})

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: Provider())
    monkeypatch.setattr(settings, "SUPABASE_ANON_KEY", "test-public-key")
    request = RegisterRequest(
        email="signup@example.com",
        password="TestSignupPassword123!",
        email_redirect_to="http://127.0.0.1:5173/login?next=/diagnostic/saved/results",
    )
    result = await AuthService._register_via_gotrue(
        db_session,
        request.email,
        request.password,
        UserRole.STUDENT,
        request,
        False,
        None,
        None,
        None,
    )
    assert isinstance(result, VerificationRequiredResponse)
    assert requests[0][0].endswith("/auth/v1/signup")
    assert "/admin/" not in requests[0][0]
    assert "email_confirm" not in requests[0][1]["json"]
    assert requests[0][1]["params"]["redirect_to"] == request.email_redirect_to
    assert await db_session.scalar(select(func.count()).select_from(AuthRefreshSession)) == 0


@pytest.mark.asyncio
async def test_pending_registration_does_not_set_auth_cookies(client, monkeypatch):
    monkeypatch.setattr(
        AuthService,
        "register",
        AsyncMock(return_value=VerificationRequiredResponse(email="signup@example.com")),
    )
    result = await client.post(
        "/api/v1/auth/register",
        json={"email": "signup@example.com", "password": "TestSignupPassword123!"},
    )
    assert result.status_code == 201
    assert result.json() == {"status": "verification_required", "email": "signup@example.com"}
    assert not result.headers.get_list("set-cookie")


@pytest.mark.asyncio
async def test_backend_provider_login_issues_native_refresh_credentials(
    client, db_session, test_student, monkeypatch
):
    monkeypatch.setattr(settings, "ENVIRONMENT", "development")
    monkeypatch.setattr(settings, "SUPABASE_URL", "https://auth.example.test")
    monkeypatch.setattr(settings, "SUPABASE_ANON_KEY", "test-public-key")
    provider_tokens = {"access_token": "provider-access", "refresh_token": "provider-refresh"}
    monkeypatch.setattr(
        httpx.AsyncClient, "post", AsyncMock(return_value=httpx.Response(200, json=provider_tokens))
    )
    user, _, refresh = await AuthService.login(
        db_session, LoginRequest(email=test_student.email, password="TestSignupPassword123!")
    )
    assert user.id == test_student.id
    assert refresh != provider_tokens["refresh_token"]
    assert await db_session.scalar(select(func.count()).select_from(AuthRefreshSession)) == 1
