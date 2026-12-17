"""Management write protection and attempt-scoped candidate document access."""

import uuid

import pytest

from app.core.security import create_access_token
from app.modules.assessments.bank_schemas import ResolvedBankAssetList
from tests.test_assessment_management import ROOT, auth, compose, create


@pytest.mark.asyncio
async def test_cookie_management_writes_require_csrf(client, test_admin):
    client.cookies.set(
        "access_token", create_access_token(subject=test_admin.id, role=test_admin.role.value)
    )
    response = await client.post(ROOT, json={"title": "Brouillon protégé"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CSRF_TOKEN_MISSING"
    client.cookies.set("csrf_token", "management-csrf-fixture")
    response = await client.post(
        ROOT,
        json={"title": "Brouillon protégé"},
        headers={"X-CSRF-Token": "management-csrf-fixture"},
    )
    assert response.status_code == 201, response.text
    assert (await client.post(f"{ROOT}/{response.json()['id']}/archive")).status_code == 403


@pytest.mark.asyncio
async def test_empty_assessment_cannot_be_published_or_sent_to_review(client, test_admin):
    row = await create(client, test_admin)
    for action in ("publish", "review"):
        response = await client.post(f"{ROOT}/{row['id']}/{action}", headers=auth(test_admin))
        assert response.status_code == 422
    detail = (await client.get(f"{ROOT}/{row['id']}", headers=auth(test_admin))).json()
    assert detail["status"] == "draft" and detail["is_published"] is False


@pytest.mark.asyncio
async def test_review_uses_the_assessment_lifecycle_and_locks_editing(
    client, db_session, test_admin
):
    row, _, _ = await compose(client, db_session, test_admin)
    response = await client.post(f"{ROOT}/{row['id']}/review", headers=auth(test_admin))
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "in_review" and response.json()["editable"] is False
    assert (
        await client.post(
            f"{ROOT}/{row['id']}/sections", headers=auth(test_admin), json={"title": "Interdite"}
        )
    ).status_code == 409


@pytest.mark.asyncio
async def test_private_assets_are_restricted_to_owned_attempt_and_assigned_question(
    client, db_session, test_admin, test_student, test_teacher, monkeypatch
):
    from app.modules.assessments import router as routes

    row, _, ids = await compose(client, db_session, test_admin, count=1)
    assert (
        await client.post(f"{ROOT}/{row['id']}/publish", headers=auth(test_admin))
    ).status_code == 200
    attempt = (
        await client.post(f"/api/v1/assessments/{row['id']}/attempts", headers=auth(test_student))
    ).json()
    calls = []

    async def resolve(db, storage, question, page, page_size):
        calls.append((question.id, question.stimulus.content_text))
        return ResolvedBankAssetList(items=[], total=0, page=page, page_size=page_size)

    monkeypatch.setattr(routes, "resolve_document_assets", resolve)
    endpoint = f"/api/v1/attempts/{attempt['id']}/questions/{ids[0]}/assets"
    allowed = await client.get(endpoint, headers=auth(test_student))
    assert allowed.status_code == 200, allowed.text
    assert calls == [(ids[0], "Texte original du document.")]
    assert (await client.get(endpoint, headers=auth(test_teacher))).status_code == 403
    assert (
        await client.get(
            endpoint.replace(str(ids[0]), str(uuid.uuid4())), headers=auth(test_student)
        )
    ).status_code == 404
    assert len(calls) == 1
