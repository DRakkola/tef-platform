"""Canonical projections, independent evidence, spaced review and opt-in retention."""

import datetime as dt
import uuid
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import func, select

from app.core.config import settings
from app.modules.billing.enums import ProductType
from app.modules.billing.learning_access import LearningAccess, utc
from app.modules.billing.models import CreditGrant, Product, ProductPrice, Subscription
from app.modules.learning.journey_models import LearningCompletion
from app.modules.learning.journey_projection import project_student
from app.modules.learning.models import SkillEvidence, SpacedReviewItem, StudentSkill
from app.modules.learning.readiness_engine import ReadinessEngine
from app.modules.learning.reminders import send_weekly_summary
from app.modules.users.models import StudentProfile
from tests.test_assessment_management import auth
from tests.test_learning_journey import exercises


@pytest.mark.asyncio
async def test_worker_projects_one_independent_document_and_preserves_other_modalities(
    client, db_session, test_student
):
    exercise = (await exercises(db_session, 1))[0]
    for key in ("first", "exposed-retry"):
        response = await client.post(
            f"/api/v1/exercises/{exercise.id}/attempts",
            headers=auth(test_student),
            json={"selected_option_index": 0, "idempotency_key": key},
        )
        assert response.status_code == 201
    assert await db_session.scalar(select(func.count()).select_from(StudentSkill)) == 0
    await project_student(db_session, test_student.id)
    projected = await db_session.scalar(
        select(StudentSkill).where(StudentSkill.user_id == test_student.id)
    )
    assert projected.attempts_count == 1
    events = (await db_session.scalars(select(LearningCompletion))).all()
    assert all(event.projected_at for event in events)
    journey = (await client.get("/api/v1/students/me/journey", headers=auth(test_student))).json()
    assert journey["projection_status"] == "current"
    assert journey["coverage"][0]["independent_observations"] == 1
    assert all(row["state"] == "not_assessed" for row in journey["coverage"][1:])


def test_teacher_review_replaces_ai_observation_without_counting_a_new_performance():
    now = dt.datetime.now(dt.UTC)
    root = str(uuid.uuid4())
    common = {
        "student_id": uuid.uuid4(),
        "skill_id": uuid.uuid4(),
        "raw_score": 60,
        "confidence": 0.85,
        "weight": 1,
        "calculation_version": "test",
        "metadata_payload": {"submission_id": root, "modality": "writing"},
    }
    first = SkillEvidence(
        **common,
        source_id=uuid.uuid4(),
        source_type="ai_evaluation",
        normalized_score=40,
        observed_at=now,
    )
    reviewed = SkillEvidence(
        **common,
        source_id=uuid.uuid4(),
        source_type="teacher_evaluation",
        normalized_score=80,
        observed_at=now + dt.timedelta(minutes=1),
    )
    estimate = ReadinessEngine.calculate_skill_estimate(
        [first, reviewed], now + dt.timedelta(minutes=2)
    )
    assert estimate["observation_count"] == 1
    assert estimate["estimate"] == 80
    assert estimate["successful_observations"] == 1


def test_accuracy_counts_each_document_once_and_keeps_the_practice_threshold():
    now = dt.datetime.now(dt.UTC)
    evidence = [
        SkillEvidence(
            source_id=uuid.uuid4(),
            source_type="exercise",
            normalized_score=score,
            observed_at=now,
            weight=1,
            confidence=1,
            metadata_payload={"document_cluster": document},
        )
        for document, score in [
            ("mixed", 0),
            ("mixed", 100),
            ("repeat", 100),
            ("repeat", 100),
            ("threshold", 65),
            ("below", 64),
        ]
    ]
    estimate = ReadinessEngine.calculate_skill_estimate(evidence, now)
    assert estimate["observation_count"] == 4
    assert estimate["successful_observations"] == 2
    assert ReadinessEngine.calculate_skill_estimate([], now)["successful_observations"] == 0


@pytest.mark.asyncio
async def test_review_view_does_not_add_evidence_and_retrieval_uses_server_attempt(
    client, db_session, test_student
):
    exercise = (await exercises(db_session, 1))[0]
    headers = auth(test_student)
    await client.post(
        f"/api/v1/exercises/{exercise.id}/attempts",
        headers=headers,
        json={"selected_option_index": 1},
    )
    review = await db_session.scalar(select(SpacedReviewItem))
    original_count = await db_session.scalar(select(func.count()).select_from(SkillEvidence))
    viewed = await client.post(
        f"/api/v1/students/me/reviews/{review.id}/outcomes",
        headers=headers,
        json={"request_key": "view-once", "outcome": "viewed"},
    )
    assert viewed.status_code == 204
    assert review.review_interval_days == 1
    assert (
        await db_session.scalar(select(func.count()).select_from(SkillEvidence)) == original_count
    )
    denied = await client.post(
        f"/api/v1/students/me/reviews/{review.id}/outcomes",
        headers=headers,
        json={"request_key": "fake-retrieval", "outcome": "retrieved"},
    )
    assert denied.status_code == 422
    session = await client.post(
        "/api/v1/practice-sessions",
        headers=headers,
        json={"request_key": "review-session", "review_id": str(review.id)},
    )
    assert session.status_code == 201, session.text
    answered = await client.post(
        f"/api/v1/practice-sessions/{session.json()['id']}/answers",
        headers=headers,
        json={"item_id": session.json()["items"][0]["id"], "selected_option_index": 0},
    )
    assert answered.status_code == 200, answered.text
    assert review.review_interval_days == 3
    assert review.review_count == 1


@pytest.mark.asyncio
async def test_prep_twenty_shared_credits_are_granted_once_per_billing_period(
    db_session, test_student, monkeypatch
):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-configured-provider")
    now = dt.datetime.now(dt.UTC)
    product = Product(sku="prep", name="Prep", product_type=ProductType.SUBSCRIPTION)
    db_session.add(product)
    await db_session.flush()
    price = ProductPrice(product_id=product.id, amount_cents=100)
    db_session.add(price)
    await db_session.flush()
    subscription = Subscription(
        user_id=test_student.id,
        product_id=product.id,
        price_id=price.id,
        provider_subscription_id="test-prep",
        current_period_start=now - dt.timedelta(days=1),
        current_period_end=now + dt.timedelta(days=29),
    )
    db_session.add(subscription)
    await db_session.flush()
    assert (await LearningAccess.decision(db_session, test_student, "ai_writing"))[
        "credit_balance"
    ] == 20
    assert (await LearningAccess.decision(db_session, test_student, "ai_speaking"))[
        "credit_balance"
    ] == 20
    await LearningAccess.consume(db_session, test_student, "ai_speaking", "oral", confirmed=True)
    assert (await LearningAccess.decision(db_session, test_student, "ai_writing"))[
        "credit_balance"
    ] == 18
    grants = (await db_session.scalars(select(CreditGrant))).all()
    assert len(grants) == 1
    assert utc(grants[0].expires_at) == utc(subscription.current_period_end)
    assert grants[0].allowed_features == ["ai_writing", "ai_speaking"]


@pytest.mark.asyncio
async def test_weekly_email_requires_opt_in_and_deduplicates_deliveries(db_session, test_student):
    provider = AsyncMock()
    provider.send_email.return_value = True
    assert await send_weekly_summary(db_session, test_student, provider) is False
    provider.send_email.assert_not_awaited()
    profile = await db_session.scalar(
        select(StudentProfile).where(StudentProfile.user_id == test_student.id)
    )
    profile.learning_preferences = {"email_reminders": True}
    assert await send_weekly_summary(db_session, test_student, provider) is True
    assert await send_weekly_summary(db_session, test_student, provider) is False
    provider.send_email.assert_awaited_once()
