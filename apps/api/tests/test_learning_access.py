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
from app.modules.billing.enums import (
    BillingInterval,
    CreditGrantType,
    ProductType,
    SubscriptionStatus,
)
from app.modules.billing.learning_access import LearningAccess
from app.modules.billing.learning_access_models import LearningReferral, LearningUsage
from app.modules.billing.learning_referrals import ReferralService
from app.modules.billing.models import (
    CreditGrant,
    Product,
    ProductEntitlement,
    ProductPrice,
    Subscription,
)
from app.modules.billing.referral_catalog import REFERRAL_REDEMPTION
from app.modules.learning.journey_models import LearningCompletion
from app.modules.users.models import StudentProfile, User, UserRole
from tests.test_assessment_management import auth, bank
from tests.test_learning_journey import exercises


@pytest.mark.asyncio
@pytest.mark.parametrize("new_packages", [False, True])
async def test_free_allowance_overview_uses_current_access_policy(
    client, db_session, test_student, monkeypatch, new_packages
):
    monkeypatch.setattr(settings, "LEARNING_PAID_PACKAGES_ENABLED", new_packages)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-configured-provider")
    path = "/api/v1/students/me/allowances"
    assert (await client.get(path)).status_code == 401

    await LearningAccess.consume(db_session, test_student, "exercises", "question-one")
    await db_session.commit()
    response = await client.get(path, headers=auth(test_student))
    assert response.status_code == 200, response.text
    items = {item["feature"]: item for item in response.json()}
    exercise = items["exercises"]
    mocks = items["mock_tests"]
    assert (exercise["included_limit"], exercise["remaining"]) == (
        (15, 14) if new_packages else (10, 9)
    )
    assert exercise["included_cycle"] == ("one_time" if new_packages else "day")
    assert bool(exercise["reset_at"]) is not new_packages
    assert mocks["included_limit"] == 1
    assert mocks["included_cycle"] == ("one_time" if new_packages else "calendar_month")
    assert items["ai_writing"]["included_limit"] == 1
    assert items["ai_writing"]["included_scope"] == ("section_a" if new_packages else None)
    assert items["ai_speaking"]["included_limit"] == 1
    if new_packages:
        assert items["ai_oral_practice"]["included_limit"] == 180
        assert items["ai_oral_practice"]["included_cycle"] == "one_time"
    else:
        assert "ai_oral_practice" not in items


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("sku", "mocks", "writing", "oral_seconds"),
    [
        ("tef-essentiel", 3, 5, 1800),
        ("tef-intensif", 10, 20, 5400),
        ("tef-vip-examen", None, 45, 12000),
    ],
)
async def test_paid_allowance_overview_reads_period_and_remaining_from_account(
    client, db_session, test_student, monkeypatch, sku, mocks, writing, oral_seconds
):
    monkeypatch.setattr(settings, "LEARNING_PAID_PACKAGES_ENABLED", True)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-configured-provider")
    now = dt.datetime.now(dt.UTC)
    product = Product(sku=sku, name=sku, product_type=ProductType.SUBSCRIPTION)
    db_session.add(product)
    await db_session.flush()
    price = ProductPrice(
        product_id=product.id,
        currency="EUR",
        billing_interval=BillingInterval.MONTHLY,
        amount_cents=1900,
    )
    db_session.add_all(
        [price]
        + [
            ProductEntitlement(
                product_id=product.id,
                feature_key=feature,
                limit_units=limit or 0,
                is_unlimited=limit is None,
            )
            for feature, limit in (
                ("exercises", None),
                ("mock_tests", mocks),
                ("ai_writing", writing),
                ("ai_oral_practice", oral_seconds),
            )
        ]
    )
    await db_session.flush()
    subscription_end = now + dt.timedelta(days=30)
    db_session.add(
        Subscription(
            user_id=test_student.id,
            product_id=product.id,
            price_id=price.id,
            provider="mock",
            provider_subscription_id=f"sub_{sku}",
            status=SubscriptionStatus.ACTIVE,
            current_period_start=now - dt.timedelta(days=1),
            current_period_end=subscription_end,
        )
    )
    await db_session.flush()
    await LearningAccess.consume(db_session, test_student, "ai_writing", "writing", reserve=True)
    assert (
        await LearningAccess.reserve_oral_connection(
            db_session, test_student, uuid.uuid4(), "oral-first", 90
        )
        == 90
    )
    await LearningAccess.settle_oral_connection(db_session, test_student.id, "oral-first", 65)

    response = await client.get("/api/v1/students/me/allowances", headers=auth(test_student))
    assert response.status_code == 200, response.text
    items = {item["feature"]: item for item in response.json()}
    assert items["exercises"]["unlimited"]
    assert items["mock_tests"]["included_limit"] == mocks
    assert items["mock_tests"]["unlimited"] is (mocks is None)
    assert items["ai_writing"]["included_limit"] == writing
    assert items["ai_writing"]["remaining"] == writing - 1
    assert items["ai_writing"]["included_scope"] is None
    oral = items["ai_oral_practice"]
    assert oral["remaining"] == oral_seconds - 65
    assert oral["included_limit"] == oral_seconds
    assert oral["included_cycle"] == "billing_period"
    assert dt.datetime.fromisoformat(oral["reset_at"]) == subscription_end
    assert oral["credit_cost"] == 0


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
    client, db_session, test_student, monkeypatch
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
    invitee.is_verified = False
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
    assert referral.reward_grant_id is None and referral.invitee_reward_grant_id is None
    invitee.is_verified = True
    await db_session.flush()
    await ReferralService.qualify(db_session, invitee.id)
    await ReferralService.qualify(db_session, invitee.id)
    assert referral.status == "credited"
    grant = await db_session.get(CreditGrant, referral.reward_grant_id)
    welcome = await db_session.get(CreditGrant, referral.invitee_reward_grant_id)
    assert grant.initial_credits == welcome.initial_credits == 5
    assert grant.allowed_features == welcome.allowed_features == [REFERRAL_REDEMPTION]
    assert welcome.user_id == invitee.id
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
    assert status["balance"] == 5
    await CreditsService.grant_credits(db_session, test_student.id, 10, CreditGrantType.PURCHASE)
    await CreditsService.consume_credits(db_session, test_student.id, 1, "ai_writing")
    await db_session.commit()
    headers = auth(test_student)
    wallet = (await client.get("/api/v1/billing/credits", headers=headers)).json()
    assert wallet["balance"] == 14
    assert wallet["writing_credits"] == wallet["speaking_credits"] == 9
    assert [(g["is_referral"], g["remaining_credits"]) for g in wallet["active_grants"]] == [
        (True, 5),
        (False, 9),
    ]
    activity = (await client.get("/api/v1/billing/usage", headers=headers)).json()
    assert activity["consumptions"][0]["feature_key"] == "ai_writing"
    assert not activity["consumptions"][0]["is_referral"]
    assert [g["is_referral"] for g in activity["grants"]] == [False, True]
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
async def test_latest_valid_invitation_locks_at_signup(
    client, db_session, test_student, monkeypatch
):
    monkeypatch.setattr(settings, "LEARNING_REFERRALS_ENABLED", True)
    second = User(email="second-referrer@example.test", role=UserRole.STUDENT, is_verified=True)
    db_session.add(second)
    await db_session.flush()
    original = await ReferralService.status(db_session, test_student)
    latest = await ReferralService.status(db_session, second)
    await db_session.commit()

    for path in (original["share_path"], latest["share_path"], "/api/v1/referrals/r/unknown123"):
        response = await client.get(path, follow_redirects=False)
        assert response.status_code == 303
        assert response.headers["location"] == "/register"
        if path == latest["share_path"]:
            assert any("HttpOnly" in cookie for cookie in response.headers.get_list("set-cookie"))
        if path.endswith("/unknown123"):
            assert "set-cookie" not in response.headers

    signup = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "new-referral@example.com",
            "password": "StrongPass!2026",
            "role": "student",
        },
    )
    assert signup.status_code == 201, signup.text
    user = await db_session.scalar(select(User).where(User.email == "new-referral@example.com"))
    referral = await db_session.scalar(
        select(LearningReferral).where(LearningReferral.invitee_id == user.id)
    )
    assert referral.inviter_id == second.id
    await client.get(original["share_path"], follow_redirects=False)
    await ReferralService.claim(db_session, user, client.cookies.get("learning_referral"))
    assert referral.inviter_id == second.id


@pytest.mark.asyncio
async def test_referral_cap_still_rewards_the_new_student(db_session, test_student, monkeypatch):
    monkeypatch.setattr(settings, "LEARNING_REFERRALS_ENABLED", True)

    async def qualified(*_args):
        return True, True, 3

    monkeypatch.setattr(ReferralService, "milestones", staticmethod(qualified))
    referrals = []
    for _ in range(5):
        invitee = User(email=f"{uuid.uuid4()}@example.com", role=UserRole.STUDENT)
        db_session.add(invitee)
        await db_session.flush()
        row = LearningReferral(inviter_id=test_student.id, invitee_id=invitee.id)
        db_session.add(row)
        await db_session.flush()
        await ReferralService.qualify(db_session, invitee.id)
        referrals.append(row)
    assert [row.status for row in referrals] == ["credited"] * 4 + ["cap_reached"]
    assert all(row.invitee_reward_grant_id for row in referrals)
    assert referrals[-1].reward_grant_id is None
    assert await CreditsService.get_balance(db_session, test_student.id, REFERRAL_REDEMPTION) == 20


@pytest.mark.asyncio
async def test_referral_mock_formats_use_independent_section_allowances(
    client, db_session, test_student, monkeypatch
):
    monkeypatch.setattr(settings, "LEARNING_REFERRALS_ENABLED", True)
    monkeypatch.setattr(settings, "LEARNING_PAID_PACKAGES_ENABLED", True)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-configured-provider")
    monkeypatch.setattr(settings, "AI_WRITING_ENABLED", True)
    monkeypatch.setattr(settings, "AI_SPEAKING_ENABLED", True)
    await CreditsService.grant_credits(
        db_session,
        test_student.id,
        7,
        CreditGrantType.PROMOTIONAL_GRANT,
        expires_at=dt.datetime.now(dt.UTC) + dt.timedelta(days=90),
        allowed_features=[REFERRAL_REDEMPTION],
    )
    await CreditsService.grant_credits(db_session, test_student.id, 10, CreditGrantType.PURCHASE)
    await db_session.commit()
    headers = auth(test_student)
    base = "/api/v1/students/me/referrals"
    assert {
        row["feature"]: (row["cost"], row["units"])
        for row in (await client.get(base, headers=headers)).json()["rates"]
    } == {
        "exercises": (1, 5),
        "mock_tests": (2, 1),
        "full_mock_tests": (5, 1),
        "ai_writing": (2, 1),
        "ai_speaking": (3, 1),
    }
    for feature, cost in (("mock_tests", 2), ("full_mock_tests", 5)):
        body = {"feature": feature, "request_id": str(uuid.uuid4())}
        result = await client.post(base + "/redeem", headers=headers, json=body)
        assert result.status_code == 201, result.text
        assert result.json()["credits"] == cost
        retry = await client.post(base + "/redeem", headers=headers, json=body)
        assert retry.json() == result.json()
    status = (await client.get(base, headers=headers)).json()
    assert status["balance"] == 0
    assert {row["feature"]: row["units"] for row in status["allowances"]} == {
        "mock_tests": 2,
        "ai_writing": 2,
        "ai_speaking": 1,
    }
    denied = await client.post(
        base + "/redeem",
        headers=headers,
        json={
            "feature": "exercises",
            "request_id": str(uuid.uuid4()),
        },
    )
    assert denied.status_code == 402

    included = await LearningAccess.consume(db_session, test_student, "mock_tests", "included")
    assert included.referral_redemption_id is None
    with pytest.raises(AppException, match="allocation"):
        await LearningAccess.consume(
            db_session, test_student, "mock_tests", "reading-only", allow_referral=False
        )
    first = await LearningAccess.consume(db_session, test_student, "mock_tests", "short-mock")
    second = await LearningAccess.consume(db_session, test_student, "mock_tests", "full-mock")
    assert first.referral_redemption_id != second.referral_redemption_id
    for scope in ("section_a", "section_b"):
        used = await LearningAccess.consume(
            db_session, test_student, "ai_writing", scope, referral_scope=scope, referral_only=True
        )
        assert used.referral_redemption_id == second.referral_redemption_id
        writing = await LearningAccess.decision(
            db_session, test_student, "ai_writing", referral_scope=scope
        )
        assert writing["referral_remaining"] == 0
    for index in range(2):
        oral = await LearningAccess.consume(db_session, test_student, "ai_speaking", str(index))
    assert oral.referral_redemption_id == second.referral_redemption_id
    legacy = await LearningAccess.decision(
        db_session, test_student, "ai_speaking", allow_referral=False
    )
    assert legacy["referral_remaining"] == 0
    assert (await LearningAccess.decision(db_session, test_student, "ai_oral_practice"))[
        "remaining"
    ] == 180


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
