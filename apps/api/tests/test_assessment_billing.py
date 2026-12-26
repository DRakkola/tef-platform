"""Assessment holds, terminal transitions and quote boundaries."""

import uuid

import pytest
from sqlalchemy import func, select

from app.core.config import settings
from app.core.exceptions import AppException
from app.modules.assessments.enums import AssessmentType, AttemptStatus
from app.modules.assessments.models import Assessment, Attempt
from app.modules.assessments.service import AssessmentService
from app.modules.billing import assessment_quotes
from app.modules.billing.assessment_usage import restore_failed_test, settle_test
from app.modules.billing.learning_access import LearningAccess
from app.modules.billing.learning_access_models import LearningUsage
from app.modules.billing.simulation_seconds import close_seconds, find_hold, hold_seconds
from app.modules.learning.simulations import assessment_quote

pytestmark = pytest.mark.asyncio


@pytest.fixture
async def exam(db_session, monkeypatch):
    monkeypatch.setattr(settings, "LEARNING_PAID_PACKAGES_ENABLED", False)
    row = Assessment(
        title="Accès",
        duration_seconds=900,
        assessment_type=AssessmentType.READING,
        is_published=True,
        max_attempts=1,
    )
    db_session.add(row)
    await db_session.commit()
    return row


async def counts(db):
    return [await db.scalar(select(func.count()).select_from(t)) for t in (Attempt, LearningUsage)]


async def test_quote_ownership_expiry_content_and_price(
    client, db_session, exam, test_student, test_teacher, student_auth_headers, monkeypatch
):
    url = f"/api/v1/assessments/{exam.id}"

    async def start(key, **extra):
        return await client.post(
            url + "/attempts", headers=student_auth_headers, json={"quote_key": key, **extra}
        )

    quote = (await client.get(url + "/access", headers=student_auth_headers)).json()
    key = quote["quote_key"]
    assert quote["quote_expires_at"] and quote["lines"][0]["reserved_units"] == 1
    assert "_terms" not in quote["lines"][0]
    assert (await start(key, price=0)).status_code == 422
    for bad in ["0" * 64, (await assessment_quote(db_session, test_teacher, exam.id))["quote_key"]]:
        assert (await start(bad)).status_code == 409
    exam.duration_seconds += 1
    await db_session.commit()
    assert (await start(key)).status_code == 409
    monkeypatch.setattr(assessment_quotes, "TTL_SECONDS", -1)
    expired = (await assessment_quote(db_session, test_student, exam.id))["quote_key"]
    assert (await start(expired)).status_code == 409
    assert await counts(db_session) == [0, 0]


async def test_confirm_resume_and_late_retry(db_session, exam, test_student):
    key = (await assessment_quote(db_session, test_student, exam.id))["quote_key"]

    async def start():
        return await AssessmentService.create_attempt(
            db_session, exam.id, test_student.id, confirmed_quote=key
        )

    attempt = await start()
    assert (await start()).id == attempt.id
    usage = await db_session.scalar(
        select(LearningUsage).where(LearningUsage.target_id == attempt.id)
    )
    assert usage.status == "reserved" and usage.assessment_terms["deadline"]
    assert not (await LearningAccess.decision(db_session, test_student, "mock_tests"))["allowed"]
    attempt.status = AttemptStatus.ABANDONED
    await settle_test(db_session, attempt)
    await settle_test(db_session, attempt)
    await db_session.commit()
    assert usage.status == "consumed" and usage.assessment_terms["outcome"] == "abandoned"
    assert (await start()).id == attempt.id
    with pytest.raises(AppException):
        await restore_failed_test(db_session, test_student.id, attempt.id, incident_id=uuid.uuid4())
    assert await counts(db_session) == [1, 1]


async def test_verified_failure_is_idempotent_and_retryable(
    db_session, exam, test_student, test_teacher
):
    attempt = await AssessmentService.create_attempt(db_session, exam.id, test_student.id)
    incident = uuid.uuid4()
    with pytest.raises(AppException) as forbidden:
        await restore_failed_test(db_session, test_teacher.id, attempt.id, incident_id=incident)
    assert forbidden.value.status_code == 404
    for _ in range(2):
        await restore_failed_test(db_session, test_student.id, attempt.id, incident_id=incident)
    with pytest.raises(AppException):
        await restore_failed_test(db_session, test_student.id, attempt.id, incident_id=uuid.uuid4())
    assert attempt.status == AttemptStatus.ABANDONED
    assert (await LearningAccess.decision(db_session, test_student, "mock_tests"))["remaining"] == 1
    assert (
        await AssessmentService.create_attempt(db_session, exam.id, test_student.id)
    ).id != attempt.id
    assert sorted(await db_session.scalars(select(LearningUsage.status))) == [
        "released",
        "reserved",
    ]


async def test_start_fault_rolls_back_even_when_caller_catches(
    db_session, exam, test_student, monkeypatch
):
    consume = LearningAccess.consume

    async def failing(*args, **kwargs):
        await consume(*args, **kwargs)
        raise RuntimeError("injected failure after debit")

    monkeypatch.setattr(LearningAccess, "consume", failing)
    with pytest.raises(RuntimeError, match="after debit"):
        await AssessmentService.create_attempt(db_session, exam.id, test_student.id)
    await db_session.commit()
    assert await counts(db_session) == [0, 0]


async def test_insufficient_allowance_no_orphan(db_session, exam, test_student):
    await LearningAccess.consume(db_session, test_student, "mock_tests", "prior")
    with pytest.raises(AppException) as exc:
        await AssessmentService.create_attempt(db_session, exam.id, test_student.id)
    assert exc.value.status_code == 402
    assert await counts(db_session) == [0, 1]


async def test_oral_hold_reconnect_close_and_duplicate_callback(
    db_session, test_student, monkeypatch
):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "fixture-provider")
    monkeypatch.setattr(settings, "AI_SPEAKING_ENABLED", True)
    session = uuid.uuid4()
    await hold_seconds(
        db_session,
        test_student,
        session,
        "hold",
        {"unlimited": False, "remaining": 900, "period": "prior-period"},
    )
    await db_session.commit()

    async def reserve(ref):
        return await LearningAccess.reserve_oral_connection(
            db_session, test_student, session, ref, 900
        )

    async def settle(ref, n):
        await LearningAccess.settle_oral_connection(db_session, test_student.id, ref, n)

    assert await reserve("first") == 900
    await settle("first", 80)
    await settle("first", 800)
    assert await reserve("second") == 820
    hold = await find_hold(db_session, test_student.id, session)
    await close_seconds(db_session, hold)
    assert hold.status == "reserved"
    await settle("second", 40)
    await close_seconds(db_session, hold)
    assert hold.units == 120 and hold.assessment_terms["released_seconds"] == 780
    with pytest.raises(AppException):
        await reserve("third")


async def test_submission_settles_once_even_after_period_change(db_session, exam, test_student):
    attempt = await AssessmentService.create_attempt(db_session, exam.id, test_student.id)
    usage = await db_session.scalar(
        select(LearningUsage).where(LearningUsage.target_id == attempt.id)
    )
    usage.period = "closed-period"
    await db_session.commit()
    for _ in range(2):
        await AssessmentService.submit_attempt(db_session, attempt.id, test_student.id)
    assert usage.status == "consumed" and usage.period == "closed-period"
    assert usage.assessment_terms["outcome"] == "submitted"
    assert await counts(db_session) == [1, 1]


async def test_seconds_clamped_to_reserved_maximum(db_session, test_student, monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "fixture-provider")
    monkeypatch.setattr(settings, "AI_SPEAKING_ENABLED", True)
    session = uuid.uuid4()
    await hold_seconds(
        db_session,
        test_student,
        session,
        "hold",
        {"unlimited": False, "remaining": 900, "period": "old"},
    )
    await db_session.commit()
    assert (
        await LearningAccess.reserve_oral_connection(
            db_session, test_student, session, "connection", 9999
        )
        == 900
    )
    await LearningAccess.settle_oral_connection(db_session, test_student.id, "connection", 1500)
    hold = await find_hold(db_session, test_student.id, session)
    await close_seconds(db_session, hold)
    assert hold.units == 900 and hold.assessment_terms["released_seconds"] == 0


async def test_inventory_preserves_unknown_and_reserved_usage(db_session, test_student):
    from app.cli.assessment_usage_report import inventory
    from app.modules.billing.models import AIUsageRecord

    db_session.add(
        AIUsageRecord(
            user_id=test_student.id, feature="mock_test", model="legacy", provider="old", units=3
        )
    )
    usage = await LearningAccess.consume(
        db_session, test_student, "mock_tests", "historic", reserve=True
    )
    await db_session.commit()
    before = await inventory(db_session)
    assert await inventory(db_session) == before
    assert before["legacy_unattributed"] == {"rows": 1, "units": 3}
    assert before["learning_usage"] == [
        {
            "rows": 1,
            "status": "reserved",
            "composition": "unknown",
            "included_units": 1,
            "wallet_credits": 0,
            "referrals": 0,
        }
    ]
    await db_session.refresh(usage)
    assert usage.status == "reserved" and usage.target_id is None and usage.assessment_terms is None


async def test_expiry_job_is_idempotent_and_never_grades(db_session, exam, test_student):
    import datetime as dt

    from app.modules.billing.assessment_usage import settle_elapsed_holds

    attempt = await AssessmentService.create_attempt(db_session, exam.id, test_student.id)
    assert await settle_elapsed_holds(db_session) == 0
    attempt.expires_at = dt.datetime.now(dt.UTC) - dt.timedelta(seconds=1)
    await db_session.flush()
    assert await settle_elapsed_holds(db_session) == 1
    assert await settle_elapsed_holds(db_session) == 0
    assert attempt.status == AttemptStatus.STARTED and attempt.submitted_at is None
    usage = await db_session.scalar(
        select(LearningUsage).where(LearningUsage.target_id == attempt.id)
    )
    assert usage.status == "consumed" and usage.assessment_terms["outcome"] == "expired"
