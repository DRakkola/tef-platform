"""End-to-end invariants for durable learning plans and sessions."""

import datetime as dt
import uuid
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select

from app.modules.admin.models import TaxonomyVersion
from app.modules.assessments.models import Skill
from app.modules.learning.enums import SkillCategory
from app.modules.learning.journey_models import LearningCompletion
from app.modules.learning.journey_service import JourneyService
from app.modules.learning.models import Exercise, ExerciseAttempt, ExerciseSkill, SpacedReviewItem
from app.modules.learning.practice_progress import comparable_trend
from tests.test_assessment_management import auth


async def exercises(db, count=3):
    # Migrated PostgreSQL requires every skill to belong to a taxonomy release.
    release = TaxonomyVersion(version=uuid.uuid4().hex, name="Practice fixtures", status="active")
    db.add(release)
    await db.flush()
    skill = Skill(
        taxonomy_version_id=release.id,
        code="reading_test_" + uuid.uuid4().hex[:8],
        name="Lecture ciblée",
        category=SkillCategory.READING,
    )
    db.add(skill)
    await db.flush()
    rows = []
    for index in range(count):
        row = Exercise(
            title=f"Lecture {index}",
            prompt=f"Question {index}",
            category=SkillCategory.READING,
            domain="reading",
            level="B1",
            difficulty=2,
            points=1,
            is_published=True,
            options_payload=[
                {"content": "Oui", "is_correct": True},
                {"content": "Non", "is_correct": False},
            ],
            explanation="Le document confirme cette réponse.",
        )
        db.add(row)
        await db.flush()
        db.add(ExerciseSkill(exercise_id=row.id, skill_id=skill.id))
        rows.append(row)
    await db.commit()
    return rows


@pytest.mark.asyncio
async def test_plan_is_durable_and_only_matching_activity_completes_task(
    client, db_session, test_student
):
    await exercises(db_session)
    headers = auth(test_student)
    first = await client.get("/api/v1/students/me/journey", headers=headers)
    assert first.status_code == 200, first.text
    data = first.json()
    assert len(data["plan"]["tasks"]) == 3
    assert data["plan"]["estimated_minutes_total"] <= data["plan"]["daily_minutes_available"]
    assert all(item["state"] == "not_assessed" for item in data["coverage"])
    assert len(data["weekly_summary"]["days"]) == 7
    assert all(not day["practiced"] for day in data["weekly_summary"]["days"])
    repeated = (await client.get("/api/v1/students/me/journey", headers=headers)).json()
    assert repeated["plan"]["id"] == data["plan"]["id"]
    assert [task["id"] for task in repeated["plan"]["tasks"]] == [
        task["id"] for task in data["plan"]["tasks"]
    ]
    task = data["plan"]["tasks"][0]
    result = await client.post(
        f"/api/v1/exercises/{task['target_entity_id']}/attempts",
        headers=headers,
        json={"selected_option_index": 1, "idempotency_key": "wrong-is-completed"},
    )
    assert result.status_code == 201, result.text
    after = (await client.get("/api/v1/students/me/journey", headers=headers)).json()
    completed = [item for item in after["plan"]["tasks"] if item["is_completed"]]
    assert len(completed) == 1 and completed[0]["id"] == task["id"]
    assert completed[0]["completed_source_id"] == result.json()["id"]
    assert after["projection_status"] == "pending"
    assert [day["practiced"] for day in after["weekly_summary"]["days"]] == [False] * 6 + [True]
    assert after["coverage"][0]["state"] == "preliminary"
    assert all(item["state"] == "not_assessed" for item in after["coverage"][1:])
    assert await db_session.scalar(select(func.count()).select_from(SpacedReviewItem)) == 1
    retry = await client.post(
        f"/api/v1/exercises/{task['target_entity_id']}/attempts",
        headers=headers,
        json={"selected_option_index": 1, "idempotency_key": "wrong-is-completed"},
    )
    assert retry.json()["id"] == result.json()["id"]
    assert await db_session.scalar(select(func.count()).select_from(LearningCompletion)) == 1


@pytest.mark.asyncio
async def test_practice_week_uses_distinct_local_dates_and_excludes_feedback(
    db_session, test_student
):
    now = dt.datetime(2026, 12, 7, 23, 30, tzinfo=dt.UTC)
    for day, source in [
        (1, "exercise"),
        (2, "review"),
        (7, "feedback"),
        (8, "exercise"),
        (8, "exercise"),
    ]:
        db_session.add(
            LearningCompletion(
                user_id=test_student.id,
                source_type=source,
                source_id=uuid.uuid4(),
                entity_id=uuid.uuid4(),
                modality="reading",
                local_date=dt.date(2026, 12, day),
            )
        )
    await db_session.flush()

    days = await JourneyService.practice_week(db_session, test_student.id, now, "Africa/Tunis")
    assert [day.date for day in days] == [dt.date(2026, 12, day) for day in range(2, 9)]
    assert [day.date.day for day in days if day.practiced] == [2, 8]


def test_comparison_counts_a_repeated_document_once():
    now = dt.datetime(2026, 12, 7, tzinfo=dt.UTC)
    evidence = [
        SimpleNamespace(
            observed_at=now + dt.timedelta(minutes=index),
            skill_id="reading-skill",
            taxonomy_version_id="active",
            metadata_payload={"level": "B1", "document_cluster": document},
            source_type="exercise",
            calculation_version="v1",
            source_id=index,
            normalized_score=score,
        )
        for index, (document, score) in enumerate(zip("ABCAAD", [50, 70, 80, 100, 100, 90]))
    ]
    assert comparable_trend(evidence[:-1])["trend"] == "insufficient_data"
    assert comparable_trend(evidence) == {
        "trend": "improving",
        "previous_accuracy": 60.0,
        "recent_accuracy": 85.0,
        "fresh_observations": 4,
    }


@pytest.mark.asyncio
async def test_session_is_owned_pinned_and_idempotent(
    client, db_session, test_student, test_teacher
):
    rows = await exercises(db_session, 2)
    headers = auth(test_student)
    started = await client.post(
        "/api/v1/practice-sessions", headers=headers, json={"request_key": "start-1", "count": 2}
    )
    assert started.status_code == 201, started.text
    session = started.json()
    assert session["total_questions"] == 2
    assert "is_correct" not in str(session["items"][0]["question"])
    assert (
        await client.get(f"/api/v1/practice-sessions/{session['id']}", headers=auth(test_teacher))
    ).status_code == 403
    replay = await client.post(
        "/api/v1/practice-sessions", headers=headers, json={"request_key": "start-1", "count": 2}
    )
    assert replay.json()["id"] == session["id"]
    exercise = next(row for row in rows if str(row.id) == session["items"][0]["exercise_id"])
    exercise.prompt = "Changed bank prompt"
    exercise.options_payload = [{"content": "New", "is_correct": True}]
    exercise.points = 9
    exercise.version += 1
    await db_session.commit()
    current = (
        await client.get(f"/api/v1/practice-sessions/{session['id']}", headers=headers)
    ).json()
    assert current["items"][0]["question"]["prompt"] != "Changed bank prompt"
    answer = await client.post(
        f"/api/v1/practice-sessions/{session['id']}/answers",
        headers=headers,
        json={"item_id": session["items"][0]["id"], "selected_option_index": 0},
    )
    assert answer.status_code == 200, answer.text
    assert answer.json()["items"][0]["result"]["points_awarded"] == 1
    repeated = await client.post(
        f"/api/v1/practice-sessions/{session['id']}/answers",
        headers=headers,
        json={"item_id": session["items"][0]["id"], "selected_option_index": 0},
    )
    assert repeated.status_code == 200 and repeated.json()["answered_count"] == 1
    assert await db_session.scalar(select(func.count()).select_from(ExerciseAttempt)) == 1
