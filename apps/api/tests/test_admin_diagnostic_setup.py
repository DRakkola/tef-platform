"""Administrators can publish an adaptive diagnostic without section-based content."""

import uuid

import pytest
from sqlalchemy import func, select

from app.core.security import create_access_token
from app.modules.admin.enums import TaxonomyLifecycleStatus
from app.modules.admin.models import AssessmentVersion, AuditEvent, SkillModality, TaxonomyVersion
from app.modules.assessments.diagnostic_seed import ensure_reading_diagnostic
from app.modules.assessments.enums import QuestionType
from app.modules.assessments.models import (
    Assessment,
    Attempt,
    Question,
    QuestionOption,
    QuestionSkillTag,
    Skill,
)


def headers(user):
    return {"Authorization": f"Bearer {create_access_token(subject=user.id, role=user.role.value)}"}


async def seed_bank(db, levels=("A2", "B1", "B2"), count=15):
    taxonomy = TaxonomyVersion(
        version="setup-tests", name="Diagnostic catalog", status=TaxonomyLifecycleStatus.ACTIVE
    )
    db.add(taxonomy)
    await db.flush()
    skill = Skill(
        code="setup.detail",
        name="Identifier un détail",
        domain="reading",
        taxonomy_version_id=taxonomy.id,
        is_active=True,
        is_assessable=True,
    )
    db.add(skill)
    await db.flush()
    db.add(SkillModality(skill_id=skill.id, modality="reading"))
    for index in range(count):
        question = Question(
            prompt=f"Question {index}",
            question_type=QuestionType.SINGLE_CHOICE,
            response_type="single_choice",
            target_cefr=levels[index % len(levels)],
            difficulty=2 + index % 3,
            points=1,
            status="published",
        )
        db.add(question)
        await db.flush()
        db.add(
            QuestionSkillTag(question_id=question.id, skill_id=skill.id, role="primary", weight=1.0)
        )
        db.add_all(
            [
                QuestionOption(
                    question_id=question.id, content="A", order_index=0, is_correct=True
                ),
                QuestionOption(
                    question_id=question.id, content="B", order_index=1, is_correct=False
                ),
            ]
        )
    await db.commit()


async def save_draft(client, admin, **payload):
    response = await client.put(
        "/api/v1/admin/diagnostic/draft", headers=headers(admin), json=payload
    )
    assert response.status_code == 200, response.text
    return response.json()["draft"]


async def publish(client, admin, draft):
    return await client.post(
        f"/api/v1/admin/diagnostic/{draft['id']}/publish",
        headers=headers(admin),
        json={"expected_updated_at": draft["updated_at"]},
    )


@pytest.mark.asyncio
async def test_setup_requires_an_administrator_and_get_does_not_create_content(
    client, db_session, test_admin, test_student
):
    assert (await client.get("/api/v1/admin/diagnostic")).status_code == 401
    assert (
        await client.get("/api/v1/admin/diagnostic", headers=headers(test_student))
    ).status_code == 403
    result = await client.get("/api/v1/admin/diagnostic", headers=headers(test_admin))
    assert result.status_code == 200
    data = result.json()
    assert data["published"] is None and data["draft"] is None
    assert data["bank"]["ready"] is False
    assert data["bank"]["eligible_questions"] == 0
    assert await db_session.scalar(select(func.count(Assessment.id))) == 0
    assert (
        await client.put("/api/v1/admin/diagnostic/draft", headers=headers(test_student), json={})
    ).status_code == 403


@pytest.mark.asyncio
async def test_admin_can_save_validate_and_publish_a_pool_based_diagnostic(
    client, db_session, test_admin
):
    await seed_bank(db_session)
    draft = await save_draft(client, test_admin)
    assert draft["is_published"] is False
    assert await ensure_reading_diagnostic(db_session) is None
    assert (await client.get("/api/v1/guest/diagnostic")).status_code == 404
    # The generic publisher must accept pool-based diagnostics without sections too.
    validation = await client.post(
        f"/api/v1/admin/content/assessments/{draft['id']}/validate", headers=headers(test_admin)
    )
    assert validation.status_code == 200
    assert validation.json()["is_valid"] is True
    result = await publish(client, test_admin, draft)
    assert result.status_code == 200, result.text
    assert result.json()["published"]["id"] == draft["id"]
    assert result.json()["draft"] is None
    public = await client.get("/api/v1/guest/diagnostic")
    assert public.status_code == 200, public.text
    assert public.json()["min_items"] == 10 and public.json()["max_items"] == 15
    from app.modules.assessments.service import AssessmentService

    assert await AssessmentService.get_recommended_assessment(db_session, test_admin.id) is None
    assert await db_session.scalar(select(func.count(AssessmentVersion.id))) == 1
    assert await db_session.scalar(select(func.count(AuditEvent.id))) >= 2
    assert await db_session.scalar(select(func.count(Question.id))) == 15


@pytest.mark.asyncio
@pytest.mark.parametrize("levels,count", [(("A2", "B1", "B2"), 9), (("A2", "B1"), 15)])
async def test_publication_is_blocked_by_insufficient_or_incomplete_bank(
    client, db_session, test_admin, levels, count
):
    await seed_bank(db_session, levels=levels, count=count)
    draft = await save_draft(client, test_admin)
    result = await publish(client, test_admin, draft)
    assert result.status_code == 422
    assert result.json()["error"]["code"] == "PUBLISHING_VALIDATION_FAILED"
    assert (await client.get("/api/v1/guest/diagnostic")).status_code == 404


@pytest.mark.asyncio
async def test_replacement_keeps_existing_attempts_and_config_intact(
    client, db_session, test_admin, test_student
):
    await seed_bank(db_session)
    first = await save_draft(client, test_admin, title="Premier diagnostic")
    assert (await publish(client, test_admin, first)).status_code == 200
    started = await client.post("/api/v1/guest/diagnostic/attempts", headers=headers(test_student))
    assert started.status_code == 200, started.text
    before = started.json()
    revised = await save_draft(
        client, test_admin, title="Diagnostic révisé", min_items=12, max_items=15
    )
    assert revised["id"] != first["id"]
    assert (await publish(client, test_admin, revised)).status_code == 200
    original = await db_session.get(Assessment, uuid.UUID(first["id"]))
    assert original.adaptive_config["min_items"] == 10
    assert original.is_published is False
    attempt = await db_session.get(Attempt, uuid.UUID(before["id"]))
    assert str(attempt.assessment_id) == first["id"]
    resumed = await client.post("/api/v1/guest/diagnostic/attempts", headers=headers(test_student))
    assert resumed.json()["id"] == before["id"]
    assert resumed.json()["expires_at"] == before["expires_at"]
    current = await client.get("/api/v1/guest/diagnostic")
    assert current.json()["title"] == "Diagnostic révisé"


@pytest.mark.asyncio
async def test_unpublishing_is_explicit_and_restart_does_not_reactivate_it(
    client, db_session, test_admin
):
    await seed_bank(db_session)
    draft = await save_draft(client, test_admin)
    assert (await publish(client, test_admin, draft)).status_code == 200
    result = await client.post(
        f"/api/v1/admin/diagnostic/{draft['id']}/unpublish", headers=headers(test_admin)
    )
    assert result.status_code == 200
    assert result.json()["published"] is None
    assert await ensure_reading_diagnostic(db_session) is None
    assert await db_session.scalar(select(func.count(Assessment.id))) == 1


@pytest.mark.asyncio
async def test_stale_draft_cannot_be_published_and_question_limits_are_validated(
    client, db_session, test_admin
):
    await seed_bank(db_session)
    first = await save_draft(client, test_admin)
    revised = await save_draft(client, test_admin, title="Autre titre")
    assert first["id"] == revised["id"]
    assert (await publish(client, test_admin, first)).status_code == 409
    invalid = await client.put(
        "/api/v1/admin/diagnostic/draft",
        headers=headers(test_admin),
        json={"min_items": 15, "max_items": 10},
    )
    assert invalid.status_code == 422


@pytest.mark.asyncio
async def test_cookie_authenticated_setup_changes_require_csrf(client, db_session, test_admin):
    await seed_bank(db_session)
    client.cookies.set(
        "access_token", create_access_token(subject=test_admin.id, role=test_admin.role.value)
    )
    blocked = await client.put("/api/v1/admin/diagnostic/draft", json={})
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "CSRF_TOKEN_MISSING"
    client.cookies.set("csrf_token", "diagnostic-admin-csrf-fixture")
    csrf = {"X-CSRF-Token": "diagnostic-admin-csrf-fixture"}
    saved = await client.put("/api/v1/admin/diagnostic/draft", json={}, headers=csrf)
    assert saved.status_code == 200, saved.text
    draft = saved.json()["draft"]
    endpoint = f"/api/v1/admin/diagnostic/{draft['id']}"
    body = {"expected_updated_at": draft["updated_at"]}
    assert (await client.post(endpoint + "/publish", json=body)).status_code == 403
    assert (await client.post(endpoint + "/publish", json=body, headers=csrf)).status_code == 200
    assert (await client.post(endpoint + "/unpublish")).status_code == 403
    assert (await client.post(endpoint + "/unpublish", headers=csrf)).status_code == 200
