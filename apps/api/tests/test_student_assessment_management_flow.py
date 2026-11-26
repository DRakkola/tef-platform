"""Student delivery of admin-managed reading/listening assessments."""

import datetime
import uuid

import pytest
from sqlalchemy import select

from app.modules.assessments.enums import AssessmentType, AttemptStatus
from app.modules.assessments.models import Assessment, Attempt, AttemptScore
from tests.test_assessment_management import ROOT, auth, compose


@pytest.mark.asyncio
async def test_linear_cursor_is_owned_persistent_and_controls_answer_writes(
    client, db_session, test_admin, test_student, test_teacher
):
    row, sid, ids = await compose(client, db_session, test_admin, count=3)
    reordered = await client.post(
        f"{ROOT}/{row['id']}/sections/{sid}/questions/{ids[1]}/move",
        headers=auth(test_admin),
        json={"direction": "up"},
    )
    assert reordered.status_code == 204
    updated = await client.put(
        f"{ROOT}/{row['id']}",
        headers=auth(test_admin),
        json={"title": row["title"], "duration_seconds": 120, "navigation_policy": "linear"},
    )
    assert updated.status_code == 200, updated.text
    assert (
        await client.post(f"{ROOT}/{row['id']}/publish", headers=auth(test_admin))
    ).status_code == 200
    started = (
        await client.post(f"/api/v1/assessments/{row['id']}/attempts", headers=auth(test_student))
    ).json()
    endpoint = f"/api/v1/attempts/{started['id']}"
    questions = (
        await client.get(f"/api/v1/assessments/{row['id']}", headers=auth(test_student))
    ).json()["sections"][0]["questions"]

    assert questions[0]["id"] == str(ids[1])

    async def answer(index):
        question = questions[index]
        return await client.put(
            endpoint + f"/answers/{question['id']}",
            headers=auth(test_student),
            json={"selected_option_id": question["options"][0]["id"]},
        )

    assert (await answer(1)).status_code == 409
    assert (await answer(0)).status_code == 200
    assert (
        await client.post(
            endpoint + "/navigation", headers=auth(test_teacher), json={"question_index": 1}
        )
    ).status_code == 403
    assert (
        await client.post(
            endpoint + "/navigation", headers=auth(test_student), json={"question_index": 2}
        )
    ).status_code == 409
    assert (
        await client.post(
            endpoint + "/navigation", headers=auth(test_student), json={"question_index": 1}
        )
    ).status_code == 204
    assert (
        await client.post(
            endpoint + "/navigation", headers=auth(test_student), json={"question_index": 1}
        )
    ).status_code == 204
    assert (await answer(0)).status_code == 409
    assert (await answer(1)).status_code == 200
    state = (await client.get(endpoint + "/state", headers=auth(test_student))).json()
    assert state["current_question_index"] == 1
    assert state["expires_at"] == started["expires_at"]
    resumed = (
        await client.post(f"/api/v1/assessments/{row['id']}/attempts", headers=auth(test_student))
    ).json()
    assert resumed["id"] == started["id"] and resumed["expires_at"] == started["expires_at"]
    assert (
        await client.post(
            endpoint + "/navigation", headers=auth(test_student), json={"question_index": 0}
        )
    ).status_code == 409
    assert (
        await client.post(
            endpoint + "/navigation", headers=auth(test_student), json={"question_index": 100}
        )
    ).status_code == 422
    assert (await client.post(endpoint + "/submit", headers=auth(test_student))).status_code == 200
    assert (
        await client.post(
            endpoint + "/navigation", headers=auth(test_student), json={"question_index": 2}
        )
    ).status_code == 409


@pytest.mark.asyncio
async def test_student_catalog_is_filtered_and_paginated_before_slicing(
    client, db_session, test_student
):
    db_session.add_all(
        [
            Assessment(
                title=f"Lecture {index}",
                assessment_type=AssessmentType.READING,
                duration_seconds=120,
                is_published=True,
                status="published",
            )
            for index in range(15)
        ]
    )
    db_session.add_all(
        [
            Assessment(
                title="Lecture cachée",
                assessment_type=AssessmentType.READING,
                duration_seconds=120,
                is_published=False,
            ),
            Assessment(
                title="Diagnostic séparé",
                assessment_type=AssessmentType.READING,
                duration_seconds=120,
                is_published=True,
                is_diagnostic=True,
            ),
            Assessment(
                title="Longue écoute",
                assessment_type=AssessmentType.LISTENING,
                duration_seconds=4200,
                is_published=True,
            ),
        ]
    )
    await db_session.commit()
    response = await client.get(
        "/api/v1/assessments?diagnostic=false&assessment_type=reading&search=Lecture&duration=short&page=2&page_size=12",
        headers=auth(test_student),
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["total"] == 15 and len(data["items"]) == 3
    assert all(
        item["assessment_type"] == "reading" and not item["is_diagnostic"] for item in data["items"]
    )
    empty = (await client.get("/api/v1/assessments?search=%25", headers=auth(test_student))).json()
    assert empty["items"] == [] and empty["total"] == 0
    assert (
        await client.get("/api/v1/assessments?duration=invalid", headers=auth(test_student))
    ).status_code == 422


@pytest.mark.asyncio
async def test_expired_latest_attempt_does_not_hide_another_resumable_exam(
    client, db_session, test_student
):
    now = datetime.datetime.now(datetime.UTC)
    rows = [
        Assessment(
            title=f"Exam {i}",
            assessment_type=AssessmentType.READING,
            duration_seconds=120,
            is_published=True,
        )
        for i in range(3)
    ]
    rows[2].is_diagnostic = True
    db_session.add_all(rows)
    await db_session.flush()
    attempts = [
        Attempt(
            assessment_id=row.id,
            user_id=test_student.id,
            status=AttemptStatus.STARTED,
            started_at=now - datetime.timedelta(minutes=10 - i),
            expires_at=now + datetime.timedelta(minutes=10)
            if i != 1
            else now - datetime.timedelta(seconds=10),
        )
        for i, row in enumerate(rows)
    ]
    db_session.add_all(attempts)
    await db_session.commit()
    active = (
        await client.get("/api/v1/assessments/me/active-attempt", headers=auth(test_student))
    ).json()
    assert active["id"] == str(attempts[0].id)
    history = (
        await client.get(
            "/api/v1/assessments/me/history?limit=1&offset=0", headers=auth(test_student)
        )
    ).json()
    assert len(history) == 1 and history[0]["id"] == str(attempts[1].id)
    assert history[0]["status"] == "expired" and history[0]["score_percentage"] is None
    assert (
        await db_session.scalar(
            select(AttemptScore).where(AttemptScore.attempt_id == attempts[1].id)
        )
        is None
    )
    assert (
        await client.get(
            "/api/v1/assessments/me/history?limit=1&offset=1", headers=auth(test_student)
        )
    ).json() == []
    assert (
        await client.get(
            f"/api/v1/assessments/me/history?assessment_id={rows[0].id}", headers=auth(test_student)
        )
    ).json() == []
    assert (
        await client.post(
            f"/api/v1/attempts/{attempts[1].id}/navigation",
            headers=auth(test_student),
            json={"question_index": 0},
        )
    ).status_code == 409


@pytest.mark.asyncio
async def test_navigation_cookie_mutation_requires_csrf(client, test_student):
    from app.core.security import create_access_token

    client.cookies.set(
        "access_token", create_access_token(test_student.id, test_student.role.value)
    )
    response = await client.post(
        f"/api/v1/attempts/{uuid.uuid4()}/navigation", json={"question_index": 0}
    )
    assert response.status_code == 403 and response.json()["error"]["code"] == "CSRF_TOKEN_MISSING"


@pytest.mark.asyncio
async def test_catalog_and_details_use_published_question_level_and_points(
    client, db_session, test_admin, test_student
):
    from app.modules.assessments.models import Question

    row, _, ids = await compose(client, db_session, test_admin)
    assert (
        await client.post(f"{ROOT}/{row['id']}/publish", headers=auth(test_admin))
    ).status_code == 200
    for question_id in ids:
        question = await db_session.get(Question, question_id)
        question.level = "C2"
        question.points = 50
    await db_session.commit()
    catalog = (
        await client.get(
            "/api/v1/assessments?diagnostic=false&level=B1", headers=auth(test_student)
        )
    ).json()
    assert catalog["total"] == 1
    assert catalog["items"][0]["level"] == "B1" and catalog["items"][0]["total_points"] == 2
    assert (
        await client.get(
            "/api/v1/assessments?diagnostic=false&level=C2", headers=auth(test_student)
        )
    ).json()["total"] == 0
    detail = (
        await client.get(f"/api/v1/assessments/{row['id']}", headers=auth(test_student))
    ).json()
    assert detail["level"] == "B1"
    assert all(
        question["level"] == "B1" and question["points"] == 1
        for question in detail["sections"][0]["questions"]
    )
