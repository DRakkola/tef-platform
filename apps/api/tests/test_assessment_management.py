"""Creation, bank composition, immutable versions and server-timed operational tracking."""

import datetime
import uuid

import pytest
from sqlalchemy import delete, func, select

from app.core.security import create_access_token
from app.modules.admin.models import QuestionVersion
from app.modules.assessments.enums import AssessmentType, AttemptStatus, QuestionType
from app.modules.assessments.models import (
    Assessment,
    Attempt,
    AttemptAnswer,
    AttemptScore,
    Question,
    QuestionOption,
    Stimulus,
)

ROOT = "/api/v1/admin/assessments"


def auth(user):
    return {"Authorization": f"Bearer {create_access_token(subject=user.id, role=user.role.value)}"}


async def bank(db, count=3, modality="reading"):
    ids = []
    for index in range(count):
        stimulus = Stimulus(
            title=f"Document {index}",
            modality=modality,
            content_text="Texte original du document.",
            content_hash=uuid.uuid4().hex,
        )
        db.add(stimulus)
        await db.flush()
        q = Question(
            prompt=f"Question originale {index}",
            question_type=QuestionType.SINGLE_CHOICE,
            response_type="single_choice",
            level="B1",
            target_cefr="B1",
            difficulty=3,
            points=1,
            status="published",
            stimulus_id=stimulus.id,
            version=1,
        )
        db.add(q)
        await db.flush()
        options = [
            QuestionOption(
                question_id=q.id, content="Bonne réponse", order_index=0, is_correct=True
            ),
            QuestionOption(
                question_id=q.id, content="Autre réponse", order_index=1, is_correct=False
            ),
        ]
        db.add_all(options)
        await db.flush()
        snapshot = {
            "prompt": q.prompt,
            "instructions": None,
            "question_type": "single_choice",
            "response_type": "single_choice",
            "difficulty": 3,
            "level": "B1",
            "target_cefr": "B1",
            "points": 1,
            "penalty_points": 0,
            "options": [
                {
                    "id": str(o.id),
                    "content": o.content,
                    "order_index": o.order_index,
                    "is_correct": o.is_correct,
                }
                for o in options
            ],
            "skill_tags": [],
            "stimulus": {
                "id": str(stimulus.id),
                "version": 1,
                "title": stimulus.title,
                "modality": modality,
                "content_text": stimulus.content_text,
                "text_format": "plain_text",
            },
        }
        db.add(
            QuestionVersion(
                question_id=q.id,
                version=1,
                prompt=q.prompt,
                question_type="single_choice",
                difficulty=3,
                level="B1",
                points=1,
                options_snapshot=snapshot["options"],
                snapshot_payload=snapshot,
            )
        )
        ids.append(q.id)
    await db.commit()
    return ids


async def create(client, admin, **values):
    result = await client.post(
        ROOT,
        headers=auth(admin),
        json={"title": "Simulation lecture", "duration_seconds": 120, **values},
    )
    assert result.status_code == 201, result.text
    return result.json()


async def section(client, admin, assessment, title="Première section"):
    result = await client.post(
        f"{ROOT}/{assessment['id']}/sections", headers=auth(admin), json={"title": title}
    )
    assert result.status_code == 201, result.text
    return result.json()["id"]


async def compose(client, db, admin, *, count=2):
    ids = await bank(db, count)
    row = await create(client, admin)
    sid = await section(client, admin, row)
    result = await client.post(
        f"{ROOT}/{row['id']}/sections/{sid}/questions",
        headers=auth(admin),
        json={"question_ids": [str(q) for q in ids]},
    )
    assert result.status_code == 204, result.text
    return row, sid, ids


@pytest.mark.asyncio
async def test_management_requires_admin_and_validates_real_creation_values(
    client, test_admin, test_student
):
    assert (await client.get(ROOT)).status_code == 401
    assert (await client.get(ROOT, headers=auth(test_student))).status_code == 403
    assert (
        await client.post(
            ROOT,
            headers=auth(test_admin),
            json={"title": " ", "assessment_type": "writing", "duration_seconds": -1},
        )
    ).status_code == 422
    row = await create(client, test_admin)
    assert row["editable"] is True and row["status"] == "draft"
    assert row["scoring_policy"] == "standard_points"
    assert row["question_count"] == row["attempt_count"] == 0
    invalid = await client.get(ROOT + "?page=0&page_size=500", headers=auth(test_admin))
    assert invalid.status_code == 422


@pytest.mark.asyncio
async def test_list_filters_search_and_pagination_use_the_database(client, db_session, test_admin):
    db_session.add_all(
        [
            Assessment(
                title=f"Lecture {i}",
                assessment_type=AssessmentType.READING,
                duration_seconds=120,
                status="draft",
                is_published=False,
            )
            for i in range(23)
        ]
    )
    db_session.add_all(
        [
            Assessment(
                title="Écoute publiée",
                assessment_type=AssessmentType.LISTENING,
                duration_seconds=120,
                status="published",
                is_published=True,
            ),
            Assessment(
                title="Diagnostic hors catalogue",
                assessment_type=AssessmentType.READING,
                duration_seconds=120,
                is_diagnostic=True,
                is_published=True,
            ),
            Assessment(
                title="Literal% title",
                assessment_type=AssessmentType.READING,
                duration_seconds=120,
                status="draft",
                is_published=False,
            ),
        ]
    )
    await db_session.commit()
    result = (
        await client.get(
            ROOT + "?assessment_type=reading&status=draft&page=2&page_size=10",
            headers=auth(test_admin),
        )
    ).json()
    assert result["total"] == 24 and len(result["items"]) == 10
    assert result["status_counts"] == {"draft": 24}
    literal = (await client.get(ROOT + "?q=Literal%25", headers=auth(test_admin))).json()
    assert literal["total"] == 1
    assert literal["items"][0]["title"] == "Literal% title"


@pytest.mark.asyncio
async def test_bank_attachment_reuse_reorder_and_removal_are_scoped(client, db_session, test_admin):
    row, sid, ids = await compose(client, db_session, test_admin, count=3)
    endpoint = f"{ROOT}/{row['id']}/sections/{sid}/questions"
    initial = (await client.get(endpoint, headers=auth(test_admin))).json()
    assert [q["id"] for q in initial["items"]] == [str(q) for q in ids]
    assert all(q["question_version_id"] for q in initial["items"])
    duplicate = await client.post(
        endpoint, headers=auth(test_admin), json={"question_ids": [str(ids[0])]}
    )
    assert duplicate.status_code == 409
    assert (
        await client.post(
            endpoint + f"/{ids[1]}/move", headers=auth(test_admin), json={"direction": "up"}
        )
    ).status_code == 204
    moved = (await client.get(endpoint, headers=auth(test_admin))).json()
    assert moved["items"][0]["id"] == str(ids[1])
    other = await create(client, test_admin, title="Autre évaluation")
    invalid = await client.delete(
        f"{ROOT}/{other['id']}/sections/{sid}/questions/{ids[0]}", headers=auth(test_admin)
    )
    assert invalid.status_code == 404
    assert (
        await client.delete(endpoint + f"/{ids[0]}", headers=auth(test_admin))
    ).status_code == 204
    assert await db_session.scalar(select(func.count(Question.id))) == 3
    assert (await client.get(f"{ROOT}/{row['id']}/bank", headers=auth(test_admin))).json()[
        "total"
    ] == 1


@pytest.mark.asyncio
async def test_incompatible_or_unpublished_questions_cannot_be_attached(
    client, db_session, test_admin
):
    ids = await bank(db_session, 1, "listening")
    row = await create(client, test_admin)
    sid = await section(client, test_admin, row)
    endpoint = f"{ROOT}/{row['id']}/sections/{sid}/questions"
    assert (await client.get(f"{ROOT}/{row['id']}/bank", headers=auth(test_admin))).json()[
        "total"
    ] == 0
    assert (
        await client.post(endpoint, headers=auth(test_admin), json={"question_ids": [str(ids[0])]})
    ).status_code == 422
    question = await db_session.get(Question, ids[0])
    question.status = "draft"
    await db_session.commit()
    mixed = await create(client, test_admin, assessment_type="mixed")
    mixed_section = await section(client, test_admin, mixed)
    assert (
        await client.post(
            f"{ROOT}/{mixed['id']}/sections/{mixed_section}/questions",
            headers=auth(test_admin),
            json={"question_ids": [str(ids[0])]},
        )
    ).status_code == 422


@pytest.mark.asyncio
async def test_new_version_preserves_published_definition_and_active_attempt(
    client, db_session, test_admin, test_student, test_teacher
):
    row, _sid, _ = await compose(client, db_session, test_admin)
    published = await client.post(f"{ROOT}/{row['id']}/publish", headers=auth(test_admin))
    assert published.status_code == 200, published.text
    started = (
        await client.post(f"/api/v1/assessments/{row['id']}/attempts", headers=auth(test_student))
    ).json()
    assert (
        await client.post(
            f"{ROOT}/{row['id']}/sections", headers=auth(test_admin), json={"title": "Interdite"}
        )
    ).status_code == 409
    clone = (await client.post(f"{ROOT}/{row['id']}/fork", headers=auth(test_admin))).json()
    assert clone["id"] != row["id"] and clone["version"] == 2
    assert clone["forked_from_id"] == row["id"]
    assert (await db_session.get(Assessment, uuid.UUID(row["id"]))).is_published is True
    settings = {"title": "Simulation révisée", "duration_seconds": 240}
    assert (
        await client.put(f"{ROOT}/{clone['id']}", headers=auth(test_admin), json=settings)
    ).status_code == 200
    assert (
        await client.post(f"{ROOT}/{clone['id']}/publish", headers=auth(test_admin))
    ).status_code == 200
    original = await db_session.get(Assessment, uuid.UUID(row["id"]))
    await db_session.refresh(original)
    assert original.duration_seconds == 120 and original.is_published is False
    taking = await client.get(f"/api/v1/assessments/{row['id']}", headers=auth(test_student))
    assert taking.status_code == 200, taking.text
    assert taking.json()["duration_seconds"] == 120
    resumed = await client.post(
        f"/api/v1/assessments/{row['id']}/attempts", headers=auth(test_student)
    )
    assert resumed.status_code == 201, resumed.text
    assert resumed.json()["id"] == started["id"]
    assert (
        await client.get(f"/api/v1/assessments/{row['id']}", headers=auth(test_teacher))
    ).status_code == 404
    attempt = await db_session.get(Attempt, uuid.UUID(started["id"]))
    assert (
        attempt.expires_at.replace(tzinfo=datetime.UTC)
        - attempt.started_at.replace(tzinfo=datetime.UTC)
    ).total_seconds() == 120
    versions = (await client.get(f"{ROOT}/{clone['id']}/versions", headers=auth(test_admin))).json()
    assert [v["version"] for v in versions["items"]] == [2, 1]


@pytest.mark.asyncio
async def test_bank_edits_do_not_replace_delivered_content_or_selected_option_ids(
    client, db_session, test_admin, test_student
):
    row, _sid, ids = await compose(client, db_session, test_admin, count=1)
    assert (
        await client.post(f"{ROOT}/{row['id']}/publish", headers=auth(test_admin))
    ).status_code == 200
    started = (
        await client.post(f"/api/v1/assessments/{row['id']}/attempts", headers=auth(test_student))
    ).json()
    first = (
        await client.get(f"/api/v1/assessments/{row['id']}", headers=auth(test_student))
    ).json()["sections"][0]["questions"][0]
    old_option = first["options"][0]["id"]
    assert "is_correct" not in first["options"][0]
    q = await db_session.get(Question, ids[0])
    q.prompt = "Nouvelle version à ne pas livrer"
    q.version = 2
    await db_session.execute(delete(QuestionOption).where(QuestionOption.question_id == q.id))
    await db_session.commit()
    refreshed = (
        await client.get(f"/api/v1/assessments/{row['id']}", headers=auth(test_student))
    ).json()["sections"][0]["questions"][0]
    assert refreshed["prompt"] == first["prompt"]
    assert refreshed["stimulus"]["content_text"] == "Texte original du document."
    answer = await client.put(
        f"/api/v1/attempts/{started['id']}/answers/{ids[0]}",
        headers=auth(test_student),
        json={"selected_option_id": old_option},
    )
    assert answer.status_code == 200, answer.text
    result = await client.post(
        f"/api/v1/attempts/{started['id']}/submit", headers=auth(test_student)
    )
    assert result.status_code == 200, result.text
    assert result.json()["score"]["percentage"] == 100
    assert result.json()["sections"][0]["questions"][0]["prompt"] == first["prompt"]
    stored = await db_session.scalar(
        select(AttemptAnswer).where(AttemptAnswer.attempt_id == uuid.UUID(started["id"]))
    )
    assert str(stored.selected_option_id) == old_option


@pytest.mark.asyncio
async def test_tracking_uses_server_expiry_without_fabricating_a_score(
    client, db_session, test_admin, test_student
):
    row, _, _ = await compose(client, db_session, test_admin, count=1)
    assert (
        await client.post(f"{ROOT}/{row['id']}/publish", headers=auth(test_admin))
    ).status_code == 200
    started = (
        await client.post(f"/api/v1/assessments/{row['id']}/attempts", headers=auth(test_student))
    ).json()
    attempt = await db_session.get(Attempt, uuid.UUID(started["id"]))
    attempt.expires_at = datetime.datetime.now(datetime.UTC) - datetime.timedelta(seconds=1)
    await db_session.commit()
    result = await client.get(
        f"{ROOT}/{row['id']}/attempts?status=expired&page_size=1", headers=auth(test_admin)
    )
    assert result.status_code == 200, result.text
    data = result.json()
    assert data["total"] == 1 and data["items"][0]["status"] == "expired"
    assert data["items"][0]["score_percentage"] is None
    assert await db_session.scalar(select(func.count(AttemptScore.id))) == 0
    await db_session.refresh(attempt)
    assert attempt.status == AttemptStatus.STARTED


@pytest.mark.asyncio
async def test_fork_preserves_a_valid_legacy_publication_before_copying(
    client, db_session, test_admin
):
    row, _, _ = await compose(client, db_session, test_admin)
    legacy = await db_session.get(Assessment, uuid.UUID(row["id"]))
    legacy.is_published = True
    legacy.status = "published"
    await db_session.commit()
    copied = await client.post(f"{ROOT}/{row['id']}/fork", headers=auth(test_admin))
    assert copied.status_code == 201, copied.text
    history = (
        await client.get(f"{ROOT}/{copied.json()['id']}/versions", headers=auth(test_admin))
    ).json()
    assert history["total"] == 1
    assert history["items"][0]["assessment_id"] == row["id"]
    await db_session.refresh(legacy)
    assert legacy.is_published is True
