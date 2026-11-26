"""Allowance accounting, credit restrictions and verified referral activation."""

import datetime as dt
import uuid

import pytest
from sqlalchemy import func, select

from app.core.config import settings
from app.core.exceptions import AppException
from app.modules.assessments.enums import AssessmentType, AttemptStatus
from app.modules.assessments.models import Assessment, Attempt, AttemptAnswer
from app.modules.billing.credits_service import CreditsService
from app.modules.billing.enums import CreditGrantType
from app.modules.billing.learning_access import LearningAccess
from app.modules.billing.learning_access_models import LearningReferral, LearningUsage
from app.modules.billing.learning_referrals import ReferralService
from app.modules.billing.models import CreditGrant
from app.modules.learning.journey_models import LearningCompletion
from app.modules.users.models import StudentProfile, User, UserRole
from tests.test_assessment_management import auth, bank
from tests.test_learning_journey import exercises


@pytest.mark.asyncio
async def test_daily_quota_counts_questions_not_retries_or_shared_keys(
    client, db_session, test_student
):
    rows = await exercises(db_session, 11)
    for row in rows[:10]:
        response = await client.post(
            f"/api/v1/exercises/{row.id}/attempts",
            headers=auth(test_student),
            json={"selected_option_index": 0, "idempotency_key": "same-key-different-exercise"},
        )
        assert response.status_code == 201, response.text
    decision = (
        await client.get("/api/v1/students/me/access/exercises", headers=auth(test_student))
    ).json()
    assert decision["remaining"] == 0 and decision["allowed"] is False
    retry = await client.post(
        f"/api/v1/exercises/{rows[0].id}/attempts",
        headers=auth(test_student),
        json={"selected_option_index": 0, "idempotency_key": "same-key-different-exercise"},
    )
    assert retry.status_code == 201
    denied = await client.post(
        f"/api/v1/exercises/{rows[10].id}/attempts",
        headers=auth(test_student),
        json={"selected_option_index": 0, "idempotency_key": "same-key-different-exercise"},
    )
    assert denied.status_code == 402
    assert (
        await db_session.scalar(
            select(func.count())
            .select_from(LearningUsage)
            .where(LearningUsage.feature == "exercises")
        )
        == 10
    )


@pytest.mark.asyncio
async def test_credit_confirmation_release_generations_and_restrictions(
    db_session, test_student, monkeypatch
):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-configured-provider")
    await LearningAccess.consume(db_session, test_student, "ai_writing", "trial")
    await CreditsService.grant_credits(
        db_session,
        test_student.id,
        5,
        CreditGrantType.PROMOTIONAL_GRANT,
        allowed_features=["ai_writing", "ai_speaking"],
    )
    await db_session.commit()
    with pytest.raises(AppException) as error:
        await LearningAccess.consume(db_session, test_student, "ai_writing", "job")
    assert error.value.code == "CREDIT_CONFIRMATION_REQUIRED"
    for generation in [1, 2]:
        await LearningAccess.consume(
            db_session, test_student, "ai_writing", "job", confirmed=True, reserve=True
        )
        await LearningAccess.consume(
            db_session, test_student, "ai_writing", "job", confirmed=True, reserve=True
        )
        assert await CreditsService.get_balance(db_session, test_student.id, "ai_writing") == 4
        await LearningAccess.release(db_session, test_student.id, "ai_writing", "job")
        await LearningAccess.release(db_session, test_student.id, "ai_writing", "job")
        assert await CreditsService.get_balance(db_session, test_student.id, "ai_writing") == 5
    with pytest.raises(AppException) as blocked:
        await CreditsService.consume_credits(db_session, test_student.id, 1, "teacher_lesson")
    assert blocked.value.code == "INSUFFICIENT_CREDITS"
    assert await CreditsService.get_balance(db_session, test_student.id) == 5


async def baseline(db, user):
    ids = await bank(db, count=10)
    definition = Assessment(
        title="Diagnostic",
        assessment_type=AssessmentType.READING,
        duration_seconds=120,
        is_published=True,
        is_diagnostic=True,
    )
    db.add(definition)
    await db.flush()
    attempt = Attempt(
        assessment_id=definition.id,
        user_id=user.id,
        status=AttemptStatus.SUBMITTED,
        started_at=dt.datetime.now(dt.UTC),
        submitted_at=dt.datetime.now(dt.UTC),
    )
    db.add(attempt)
    await db.flush()
    from app.modules.assessments.models import AttemptScore

    db.add(
        AttemptScore(
            attempt_id=attempt.id,
            total_points=7,
            max_points=10,
            percentage=70,
            estimated_level="B1",
            skill_scores={},
        )
    )
    db.add_all(
        [
            AttemptAnswer(attempt_id=attempt.id, question_id=q, answered_at=dt.datetime.now(dt.UTC))
            for q in ids
        ]
    )
    await db.flush()


@pytest.mark.asyncio
async def test_referral_requires_three_distinct_days_and_rewards_only_once(
    db_session, test_student, monkeypatch
):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-configured-provider")
    monkeypatch.setattr(settings, "LEARNING_REFERRALS_ENABLED", True)
    invitee = User(
        email=uuid.uuid4().hex + "@example.test",
        role=UserRole.STUDENT,
        is_verified=True,
        is_active=True,
    )
    db_session.add(invitee)
    await db_session.flush()
    db_session.add(StudentProfile(user_id=invitee.id))
    referral = LearningReferral(
        inviter_id=test_student.id,
        invitee_id=invitee.id,
        qualifying_timezone="UTC",
        created_at=dt.datetime.now(dt.UTC) - dt.timedelta(days=4),
    )
    db_session.add(referral)
    await baseline(db_session, invitee)
    for days in [2, 1, 1]:
        stamp = dt.datetime.now(dt.UTC) - dt.timedelta(days=days)
        db_session.add(
            LearningCompletion(
                user_id=invitee.id,
                source_type="exercise",
                source_id=uuid.uuid4(),
                entity_id=uuid.uuid4(),
                modality="reading",
                local_date=stamp.date(),
                created_at=stamp,
            )
        )
    await db_session.flush()
    await ReferralService.qualify(db_session, invitee.id)
    assert referral.reward_grant_id is None
    db_session.add(
        LearningCompletion(
            user_id=invitee.id,
            source_type="exercise",
            source_id=uuid.uuid4(),
            entity_id=uuid.uuid4(),
            modality="reading",
            local_date=dt.datetime.now(dt.UTC).date(),
        )
    )
    await db_session.flush()
    await ReferralService.qualify(db_session, invitee.id)
    await ReferralService.qualify(db_session, invitee.id)
    assert referral.status == "credited"
    grant = await db_session.get(CreditGrant, referral.reward_grant_id)
    assert grant.initial_credits == 5 and grant.allowed_features == ["ai_writing", "ai_speaking"]
    assert (
        await db_session.scalar(
            select(func.count())
            .select_from(CreditGrant)
            .where(CreditGrant.user_id == test_student.id)
        )
        == 1
    )
    status = await ReferralService.status(db_session, test_student)
    assert status["credits_earned_this_month"] == 5
    existing = User(
        email=uuid.uuid4().hex + "@example.test", role=UserRole.STUDENT, is_verified=True
    )
    db_session.add(existing)
    await db_session.flush()
    await ReferralService.claim(db_session, existing, ReferralService.token(status["code"]))
    assert (
        await db_session.scalar(
            select(LearningReferral.id).where(LearningReferral.invitee_id == existing.id)
        )
        is None
    )


@pytest.mark.asyncio
async def test_onboarding_rejects_reserved_preferences_and_invalid_timezone(client, test_student):
    for body in [
        {"timezone": "Not/AZone"},
        {"daily_minutes_available": 17},
        {"learning_preferences": {"quota_timezone": "Pacific/Honolulu"}},
    ]:
        response = await client.put(
            "/api/v1/students/me/onboarding", headers=auth(test_student), json=body
        )
        assert response.status_code == 422, response.text
