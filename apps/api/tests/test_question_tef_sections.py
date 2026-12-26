"""TEF sections are saved on questions and filtered before pagination."""

import pytest

from app.modules.assessments.models import Question, TaskType

ROOT = "/api/v1/admin/content/questions"


@pytest.mark.asyncio
async def test_question_section_assignment_and_filters(client, admin_auth_headers, db_session):
    radio = TaskType(code="radio_broadcast", name="Radio", modality="listening")
    db_session.add(radio)
    await db_session.flush()
    rows = [
        Question(prompt="Chronique du matin", task_type_id=radio.id),
        Question(prompt="Chronique du soir", task_type_id=radio.id),
        Question(
            prompt="Écoute analytique",
            task_type_id=radio.id,
            bank_payload={"source_metadata": {"section_title": "Documents oraux analytiques"}},
        ),
    ]
    db_session.add_all(rows)
    await db_session.flush()
    assert [row.tef_section for row in rows] == ["CO3", "CO3", "CO4"]
    result = await client.get(
        ROOT,
        params={"modality": "listening", "tef_section": "CO3", "page_size": 1, "page": 2},
        headers=admin_auth_headers,
    )
    assert result.status_code == 200, result.text
    assert result.json()["total"] == 2
    assert [item["tef_section"] for item in result.json()["items"]] == ["CO3"]
    invalid = await client.get(ROOT, params={"tef_section": "CO5"}, headers=admin_auth_headers)
    assert invalid.status_code == 422


@pytest.mark.asyncio
async def test_manual_section_create_edit_and_modality(client, admin_auth_headers, db_session):
    task = TaskType(code="press_article", name="Presse", modality="reading")
    db_session.add(task)
    await db_session.flush()
    create = await client.post(
        ROOT,
        headers=admin_auth_headers,
        json={
            "prompt": "Quelle est la position de l’auteur ?",
            "task_type_id": str(task.id),
        },
    )
    assert create.status_code == 201, create.text
    assert create.json()["tef_section"] == "CE5"
    url = f"{ROOT}/{create.json()['id']}"
    edit = await client.put(url, headers=admin_auth_headers, json={"tef_section": "CE4"})
    assert edit.status_code == 200, edit.text
    assert (await client.get(url, headers=admin_auth_headers)).json()["tef_section"] == "CE4"
    mismatch = await client.put(url, headers=admin_auth_headers, json={"tef_section": "CO2"})
    assert mismatch.status_code == 422
    assert mismatch.json()["error"]["code"] == "TEF_SECTION_MODALITY"
