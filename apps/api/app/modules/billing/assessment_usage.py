"""Assessment-specific transitions on the existing learning ledger. Never commit here."""

import uuid

from sqlalchemy import and_, select

from app.core.exceptions import AppException
from app.modules.assessments.enums import AssessmentType, AttemptStatus
from app.modules.assessments.models import Assessment, Attempt, AttemptScore
from app.modules.billing.assessment_quotes import POLICY, changed
from app.modules.billing.learning_access import LearningAccess, utc
from app.modules.billing.learning_access_models import LearningUsage
from app.modules.users.models import User


async def reserve_test(db, user, attempt, assessment, quote):
    """Caller holds the owner lock. Assembly has succeeded and all writes share a savepoint."""
    line = quote["lines"][0]
    if not attempt.confirmation_id and (
        line["source"] in ("pack", "referral_allowance", "wallet")
        or (line["source"] == "included" and line["period_basis"] == "billing_period")
    ):
        raise AppException(
            "Confirmez le devis avant de commencer.", "CREDIT_CONFIRMATION_REQUIRED", 409
        )
    usage = await LearningAccess.consume(
        db,
        user,
        "mock_tests",
        str(attempt.id),
        reserve=True,
        allow_referral=assessment.assessment_type.value == "mixed",
    )
    if usage.status != "reserved" or usage.target_id is not None or usage.generation != 1:
        raise changed()
    source = (
        "wallet"
        if usage.credits
        else "referral_allowance"
        if usage.referral_redemption_id
        else "included"
        if usage.units
        else "unlimited"
        if line["source"] == "unlimited"
        else "pack"
    )
    if line["source"] != source or usage.credits != line["wallet_cost"]:
        raise changed()
    usage.target_id = attempt.id
    usage.assessment_terms = {
        "policy": POLICY,
        "source": source,
        "modality": assessment.assessment_type.value,
        "version": attempt.assessment_version,
        "deadline": utc(attempt.expires_at).isoformat(),
        "confirmation": attempt.confirmation_id,
    }
    await db.flush()


async def locked_usage(db, attempt):
    return await db.scalar(
        select(LearningUsage)
        .where(
            LearningUsage.user_id == attempt.user_id,
            LearningUsage.target_id == attempt.id,
            LearningUsage.feature == "mock_tests",
            LearningUsage.reference == str(attempt.id),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )


async def settle_test(db, attempt):
    """Called under the attempt lock. A released or legacy debit must never be recharged."""
    if attempt.status not in (
        AttemptStatus.EXPIRED,
        AttemptStatus.SUBMITTED,
        AttemptStatus.ABANDONED,
    ):
        raise AppException("Tentative en cours.", "ASSESSMENT_STILL_ACTIVE", 409)
    usage = await locked_usage(db, attempt)
    if usage and usage.assessment_terms and usage.status == "reserved":
        usage.status = "consumed"
        usage.assessment_terms = {**usage.assessment_terms, "outcome": attempt.status.value}
        await db.flush()


async def restore_failed_test(
    db, user_id: uuid.UUID, attempt_id: uuid.UUID, *, incident_id: uuid.UUID
):
    """Internal only. The caller must already have verified a delivery failure.

    A client disconnect is never proof. No public restoration authority is enabled.
    """
    if not isinstance(incident_id, uuid.UUID):
        raise AppException("Incident requis.", "INCIDENT_REQUIRED", 422)
    await db.scalar(select(User.id).where(User.id == user_id).with_for_update())
    attempt = await db.scalar(
        select(Attempt)
        .where(Attempt.id == attempt_id, Attempt.user_id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not attempt:
        raise AppException("Tentative introuvable.", "ATTEMPT_NOT_FOUND", 404)
    usage = await locked_usage(db, attempt)
    terms = usage.assessment_terms if usage else None
    if terms and usage.status == "released" and terms.get("incident") == str(incident_id):
        return
    if not terms or usage.status != "reserved" or attempt.status != AttemptStatus.STARTED:
        raise AppException("Réservation indisponible.", "RESERVATION_CONFLICT", 409)
    await LearningAccess.release(db, user_id, usage.feature, usage.reference)
    usage.assessment_terms = {**terms, "outcome": "delivery_failure", "incident": str(incident_id)}
    attempt.status = AttemptStatus.ABANDONED
    await db.flush()


async def record_diagnostic(db, attempt):
    """A started Attempt is the hold. Only an authoritative result uses a slot.

    Guest results follow their attempt until claim. Rank across prior published
    diagnostics so existing completions cannot obtain another baseline.
    """
    if not attempt.user_id or attempt.status != AttemptStatus.SUBMITTED:
        return
    ids = list(
        await db.scalars(
            select(Attempt.id)
            .join(Assessment, Assessment.id == Attempt.assessment_id)
            .join(AttemptScore, AttemptScore.attempt_id == Attempt.id)
            .where(
                Attempt.user_id == attempt.user_id,
                Assessment.is_diagnostic.is_(True),
                Assessment.assessment_type == AssessmentType.READING,
                Attempt.status == AttemptStatus.SUBMITTED,
                AttemptScore.estimated_level.is_not(None),
            )
            .order_by(Attempt.submitted_at, Attempt.id)
            .limit(2)
        )
    )
    if attempt.id not in ids:
        return
    slot = "baseline" if ids[0] == attempt.id else "legacy_retake"
    feature = "diagnostic_ce_co_baseline" if slot == "baseline" else "diagnostic_legacy_retake"
    existing = await db.scalar(
        select(LearningUsage).where(
            LearningUsage.user_id == attempt.user_id,
            LearningUsage.feature == feature,
            LearningUsage.reference == slot,
        )
    )
    if existing:
        if existing.target_id != attempt.id:
            raise AppException("Diagnostic déjà enregistré.", "DIAGNOSTIC_SLOT_CONFLICT", 409)
        return
    db.add(
        LearningUsage(
            user_id=attempt.user_id,
            feature=feature,
            reference=slot,
            period="lifetime",
            units=1,
            status="consumed",
            target_id=attempt.id,
            assessment_terms={
                "format": attempt.diagnostic_format,
                "version": attempt.assessment_version,
            },
        )
    )
    await db.flush()


async def settle_elapsed_holds(db, limit=100):
    """Close unused open test holds at their trusted deadline without grading.

    The existing component policy spends one use once delivered. This job
    changes only ledger state, never assessment status, answers or scores.
    """
    import datetime as dt

    now = dt.datetime.now(dt.UTC)
    rows = list(
        await db.scalars(
            select(LearningUsage)
            .join(
                Attempt,
                and_(
                    Attempt.id == LearningUsage.target_id, Attempt.user_id == LearningUsage.user_id
                ),
            )
            .where(
                LearningUsage.feature == "mock_tests",
                LearningUsage.status == "reserved",
                LearningUsage.assessment_terms["policy"].as_string() == POLICY,
                Attempt.status == AttemptStatus.STARTED,
                Attempt.expires_at < now,
            )
            .order_by(Attempt.expires_at, Attempt.id)
            .limit(limit)
            .with_for_update(of=LearningUsage, skip_locked=True)
            .execution_options(populate_existing=True)
        )
    )
    for usage in rows:
        usage.status = "consumed"
        usage.assessment_terms = {**usage.assessment_terms, "outcome": "expired"}
    await db.flush()
    return len(rows)
