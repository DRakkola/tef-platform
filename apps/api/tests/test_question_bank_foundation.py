"""Shared material revisions, ordered groups, admin access and public data boundaries."""

import base64
import json
import uuid
from unittest.mock import Mock

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app.core.exceptions import AppException
from app.modules.admin.bank_service import BankContentService
from app.modules.admin.models import MediaAsset, QuestionVersion
from app.modules.admin.schemas import AdminStandaloneQuestionUpdate, AdminStimulusCreate
from app.modules.admin.service import AdminContentService, MediaAssetService
from app.modules.assessments.bank_models import (
    QuestionBankAsset,
    QuestionGroupQuestion,
    QuestionGroupStimulus,
    StimulusVersion,
)
from app.modules.assessments.bank_schemas import (
    GroupQuestionInput,
    GroupStimulusInput,
    QuestionGroupUpdate,
    QuestionGroupWrite,
    StimulusPatch,
    StudentPresentation,
)
from app.modules.assessments.enums import QuestionType
from app.modules.assessments.models import Question, QuestionOption, TaskType
from app.modules.assessments.question_serializer import QuestionSerializer
from app.modules.assessments.schemas import StimulusStudentResponse


def stimulus_payload():

    return {
        "title": "EDITOR_ONLY_TITLE",
        "modality": "reading",
        "content_type": "DOCUMENT",
        "external_id": "BANK:DOC:" + uuid.uuid4().hex,
        "source_revision": 2,
        "content_blocks": [
            {
                "type": "paragraph",
                "block_id": "PUBLIC",
                "audience": "CANDIDATE",
                "runs": [{"type": "text", "text": "Le musée ouvre à 9 heures."}],
            },
            {
                "type": "paragraph",
                "block_id": "PRIVATE",
                "audience": "REVIEW_ONLY",
                "runs": [{"type": "text", "text": "SECRET_ANSWER_EVIDENCE"}],
            },
        ],
        "student_presentation": {
            "version": "tef.stimulus.presentation.v1.0.0",
            "format": "GFM",
            "document_type": "PUBLIC_NOTICE",
            "markdown": "Le musée ouvre à 9 heures.",
            "source_block_ids": ["PUBLIC"],
            "gap_tokens": [],
            "asset_refs": [],
            "data_basis": "SOURCE_TEXT",
        },
        "source_metadata": {"secret": "PRIVATE_SOURCE_METADATA"},
    }


async def question(db, stimulus, prompt="À quelle heure le musée ouvre-t-il ?"):

    item = Question(
        stimulus_id=stimulus.id,
        prompt=prompt,
        question_type=QuestionType.SINGLE_CHOICE,
        status="draft",
        bank_payload={
            "answer_key": {"correct_option_ids": ["A"]},
            "source_metadata": {"internal": "SECRET_QUESTION"},
        },
    )

    db.add(item)

    await db.flush()

    for position, content in enumerate(("9 heures", "10 heures", "11 heures", "12 heures")):
        db.add(
            QuestionOption(
                question_id=item.id, content=content, is_correct=position == 0, order_index=position
            )
        )

    await db.flush()

    return item


@pytest.mark.asyncio
@pytest.mark.parametrize("illustrated", [True, False])
async def test_editor_saves_private_option_image_with_stable_answer(
    db_session, client, admin_auth_headers, student_auth_headers, illustrated
):
    from app.modules.admin.bank_question_edits import option_image_blocks

    stimulus = await BankContentService.create_stimulus(
        db_session, AdminStimulusCreate(**stimulus_payload())
    )
    row = await question(db_session, stimulus)
    row = await AdminContentService.get_question(db_session, row.id)
    route = f"/api/v1/admin/content/questions/{row.id}"
    options = [
        {"id": str(option.id), "content": option.content, "is_correct": option.is_correct}
        for option in sorted(row.options, key=lambda choice: choice.order_index)
    ]
    if illustrated:
        source_options = [
            {
                "option_id": str(index),
                "source_label": chr(65 + index),
                "stimulus_target": None,
                "blocks": [
                    {
                        "type": "image",
                        "block_id": "IMAGE",
                        "audience": "CANDIDATE",
                        "asset": {"id": f"IMAGE:PENDING:{index}", "revision": 1},
                        "alternative_text": "Image en préparation",
                        "alternative_text_policy": "REVIEW_ONLY",
                    }
                ],
            }
            for index in range(4)
        ]
        row.bank_payload = {"format_code": "CO_AUDIO_IMAGE_MC4", "options": source_options}
        row.scoring_payload = {
            "portable_bank_v2": {
                "option_ids": {option["id"]: str(index) for index, option in enumerate(options)},
                "answer_key": {"correct_option_ids": ["0"]},
                "response_type": "SINGLE_CHOICE",
            }
        }
        await db_session.flush()
    else:
        row.bank_payload = None
        await db_session.flush()

    empty = await client.get(f"{route}/option-images", headers=admin_auth_headers)
    assert empty.status_code == 200, empty.text
    assert empty.json()["items"] == []
    assert (
        await client.get(f"{route}/option-images", headers=student_auth_headers)
    ).status_code == 403

    png = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aL9sAAAAASUVORK5CYII="
    )
    upload = await client.post(
        "/api/v1/admin/media/upload",
        files={"file": ("choice.png", png, "image/png")},
        data={"title": "Image de réponse", "media_type": "image"},
        headers=admin_auth_headers,
    )
    assert upload.status_code == 201, upload.text
    assert upload.json()["checksum"]
    options[0]["image"] = {
        "media_asset_id": upload.json()["id"],
        "alternative_text": "Une horloge indiquant neuf heures",
    }
    saved = await client.put(
        route,
        headers=admin_auth_headers,
        json={"options": options, "expected_version": row.version},
    )
    assert saved.status_code == 200, saved.text
    assert [o["id"] for o in saved.json()["options"]] == [o["id"] for o in options]
    assert saved.json()["options"][0]["is_correct"] is True
    refreshed = await AdminContentService.get_question(db_session, row.id)
    image = option_image_blocks(refreshed)[options[0]["id"]]
    assert image["alternative_text"] == options[0]["image"]["alternative_text"]
    if illustrated:
        assert image["alternative_text_policy"] == "REVIEW_ONLY"
        assert refreshed.bank_payload["answer_key"] == {"correct_option_ids": ["0"]}
        assert len(option_image_blocks(refreshed)) == 4
    previews = await client.get(f"{route}/option-images", headers=admin_auth_headers)
    assert previews.status_code == 200, previews.text
    assert [entry["asset"] for entry in previews.json()["items"]] == [image["asset"]]


def group_payload(stimulus, questions):

    return QuestionGroupWrite(
        title="EDITOR_ONLY_GROUP",
        instruction="Lisez le document.",
        modality="reading",
        stimuli=[GroupStimulusInput(stimulus_id=stimulus.id)],
        questions=[GroupQuestionInput(question_id=q.id) for q in questions],
        assembly_policy="KEEP_TOGETHER",
        source_metadata={"internal": "SECRET_GROUP"},
    )


@pytest.mark.asyncio
async def test_group_reuses_one_material_and_preserves_independent_order(db_session):

    stimulus = await BankContentService.create_stimulus(
        db_session, AdminStimulusCreate(**stimulus_payload())
    )

    first, second = (
        await question(db_session, stimulus),
        await question(db_session, stimulus, "Quelle information est donnée ?"),
    )

    payload = group_payload(stimulus, [second, first])

    version = await BankContentService.write_group(db_session, payload)

    preview = BankContentService.preview(version).model_dump(mode="json")

    assert len(preview["stimuli"]) == 1

    assert [q["id"] for q in preview["questions"]] == [str(second.id), str(first.id)]

    assert len((await db_session.scalars(select(QuestionGroupStimulus))).all()) == 1

    assert len((await db_session.scalars(select(QuestionGroupQuestion))).all()) == 2

    public = json.dumps(preview)

    for private in (
        "SECRET",
        "EDITOR_ONLY",
        "is_correct",
        "answer_key",
        "bank_payload",
        "source_metadata",
        "explanation",
    ):
        assert private not in public


@pytest.mark.asyncio
async def test_old_group_preview_survives_shared_document_edit(db_session):

    stimulus = await BankContentService.create_stimulus(
        db_session, AdminStimulusCreate(**stimulus_payload())
    )

    item = await question(db_session, stimulus)

    payload = group_payload(stimulus, [item])

    first = await BankContentService.write_group(db_session, payload)

    before = BankContentService.preview(first).model_dump(mode="json")

    await BankContentService.revise_stimulus(
        db_session,
        stimulus.id,
        StimulusPatch(expected_version=1, content_text="Le musée ouvre à 10 heures."),
    )

    assert stimulus.version == 2

    assert stimulus.student_presentation is None

    assert before == BankContentService.preview(first).model_dump(mode="json")

    second = await BankContentService.write_group(
        db_session,
        QuestionGroupUpdate(**payload.model_dump(), expected_version=1),
        group_id=first.group_id,
    )

    assert second.version == 2

    assert (
        BankContentService.preview(second).stimuli[0].content_text == "Le musée ouvre à 10 heures."
    )

    old = await BankContentService.get_group_version(db_session, first.group_id, 1)

    assert (
        BankContentService.preview(old).stimuli[0].student_presentation.markdown
        == "Le musée ouvre à 9 heures."
    )

    assert len((await db_session.scalars(select(StimulusVersion))).all()) == 2


@pytest.mark.asyncio
async def test_existing_editor_advances_a_group_pinned_draft(db_session):

    stimulus = await BankContentService.create_stimulus(
        db_session, AdminStimulusCreate(**stimulus_payload())
    )

    item = await question(db_session, stimulus)

    group = await BankContentService.write_group(db_session, group_payload(stimulus, [item]))

    before = BankContentService.preview(group).model_dump(mode="json")

    updated = await AdminContentService.update_question(
        db_session,
        item.id,
        AdminStandaloneQuestionUpdate(expected_version=1, prompt="Quel est le nouvel horaire ?"),
    )

    assert updated.version == 2

    assert updated.prompt == "Quel est le nouvel horaire ?"

    old = await db_session.scalar(
        select(QuestionVersion).where(
            QuestionVersion.question_id == item.id,
            QuestionVersion.version == 1,
        )
    )

    assert old.snapshot_payload["prompt"] == before["questions"][0]["prompt"]

    assert BankContentService.preview(group).model_dump(mode="json") == before

    with pytest.raises(AppException) as conflict:
        await AdminContentService.update_question(
            db_session,
            item.id,
            AdminStandaloneQuestionUpdate(expected_version=1, prompt="Stale edit"),
        )

    assert conflict.value.status_code == 409


@pytest.mark.asyncio
async def test_pinned_asset_is_rejected_before_deleting_storage(db_session):

    asset = MediaAsset(
        title="Graph",
        filename="chart.svg",
        content_type="image/svg+xml",
        file_size=100,
        storage_object_key="bank/private/chart.svg",
    )

    db_session.add(asset)

    await db_session.flush()

    db_session.add(
        QuestionBankAsset(
            external_id="CHART:TEST",
            source_revision=1,
            media_asset_id=asset.id,
        )
    )

    await db_session.flush()

    storage = Mock()

    with pytest.raises(AppException) as conflict:
        await MediaAssetService.delete_asset(db_session, asset.id, storage)

    assert conflict.value.status_code == 409

    storage.delete_file.assert_not_called()

    assert await db_session.get(MediaAsset, asset.id) is asset


@pytest.mark.asyncio
async def test_stale_writes_fail_without_changing_history(db_session):

    stimulus = await BankContentService.create_stimulus(
        db_session, AdminStimulusCreate(**stimulus_payload())
    )

    await BankContentService.revise_stimulus(
        db_session, stimulus.id, StimulusPatch(expected_version=1, title="Updated")
    )

    with pytest.raises(AppException) as error:
        await BankContentService.revise_stimulus(
            db_session, stimulus.id, StimulusPatch(expected_version=1, title="Stale")
        )

    assert error.value.status_code == 409

    item = await question(db_session, stimulus)

    payload = group_payload(stimulus, [item])

    first = await BankContentService.write_group(db_session, payload)

    await BankContentService.write_group(
        db_session,
        QuestionGroupUpdate(**payload.model_dump(), expected_version=1),
        group_id=first.group_id,
    )

    with pytest.raises(AppException) as error:
        await BankContentService.write_group(
            db_session,
            QuestionGroupUpdate(**payload.model_dump(), expected_version=1),
            group_id=first.group_id,
        )

    assert error.value.code == "CONCURRENT_MODIFICATION_CONFLICT"


@pytest.mark.asyncio
async def test_group_rejects_missing_primary_material_and_revision(db_session):

    stimulus = await BankContentService.create_stimulus(
        db_session, AdminStimulusCreate(**stimulus_payload())
    )

    item = await question(db_session, stimulus)

    payload = group_payload(stimulus, [item]).model_dump()

    payload["stimuli"] = []

    with pytest.raises(AppException) as error:
        async with db_session.begin_nested():
            await BankContentService.write_group(db_session, QuestionGroupWrite(**payload))

    assert error.value.code == "GROUP_CONTEXT_MISMATCH"

    payload["stimuli"] = [{"stimulus_id": stimulus.id, "version": 99}]

    with pytest.raises(AppException) as error:
        async with db_session.begin_nested():
            await BankContentService.write_group(db_session, QuestionGroupWrite(**payload))

    assert error.value.code == "STIMULUS_VERSION_NOT_FOUND"


@pytest.mark.asyncio
async def test_student_schema_and_serializer_use_only_safe_rich_view(db_session):

    stimulus = await BankContentService.create_stimulus(
        db_session, AdminStimulusCreate(**stimulus_payload())
    )

    public = StimulusStudentResponse.model_validate(stimulus).model_dump(mode="json")

    assert public["title"] == ""

    assert public["content_text"] == "Le musée ouvre à 9 heures."

    assert "SECRET" not in json.dumps(public)

    item = await question(db_session, stimulus)

    await db_session.refresh(
        item, ["stimulus", "options", "skill_tags", "provenance", "section_associations"]
    )

    snapshot = QuestionSerializer.to_frozen_snapshot(item)

    assert snapshot["bank_payload"]["answer_key"]

    assert snapshot["stimulus"]["content_blocks"][1]["audience"] == "REVIEW_ONLY"

    public_question = QuestionSerializer.to_student_dict(item)

    assert "bank_payload" not in public_question

    assert "SECRET" not in json.dumps(public_question)


def test_private_source_block_cannot_be_presentation_input():

    payload = stimulus_payload()

    payload["student_presentation"]["source_block_ids"] = ["PRIVATE"]

    with pytest.raises(ValidationError):
        AdminStimulusCreate(**payload)


@pytest.mark.parametrize(
    "markdown",
    [
        "<script>alert(1)</script>",
        "![x](https://tracker.example/image)",
        "![x](assets/../private.png)",
        "[x](javascript:alert)",
        "![x](data:image/png;base64,x)",
    ],
)
def test_student_markdown_rejects_active_or_unresolved_external_content(markdown):

    presentation = stimulus_payload()["student_presentation"]

    presentation["markdown"] = markdown

    with pytest.raises(ValidationError):
        StudentPresentation(**presentation)


def test_group_rejects_duplicate_members_and_client_authority_fields():

    stimulus_id, question_id = uuid.uuid4(), uuid.uuid4()

    payload = {
        "title": "Group",
        "modality": "reading",
        "stimuli": [{"stimulus_id": stimulus_id}],
        "questions": [{"question_id": question_id}, {"question_id": question_id}],
    }

    with pytest.raises(ValidationError):
        QuestionGroupWrite(**payload)

    payload["questions"].pop()

    payload["status"] = "published"

    with pytest.raises(ValidationError):
        QuestionGroupWrite(**payload)


@pytest.mark.asyncio
async def test_admin_api_and_existing_stimulus_endpoint(client, admin_auth_headers, db_session):

    response = await client.post(
        "/api/v1/admin/content/stimuli", headers=admin_auth_headers, json=stimulus_payload()
    )

    assert response.status_code == 201, response.text

    data = response.json()

    assert data["version"] == 1 and data["content_text"] == data["student_presentation"]["markdown"]

    from app.modules.assessments.models import Stimulus

    stimulus = await db_session.get(Stimulus, uuid.UUID(data["id"]))

    item = await question(db_session, stimulus)

    response = await client.post(
        "/api/v1/admin/content/question-groups",
        headers=admin_auth_headers,
        json=group_payload(stimulus, [item]).model_dump(mode="json"),
    )

    assert response.status_code == 201, response.text

    group_id = response.json()["group_id"]

    response = await client.get(
        f"/api/v1/admin/content/question-groups/{group_id}/preview", headers=admin_auth_headers
    )

    assert response.status_code == 200, response.text

    assert "SECRET" not in response.text and "is_correct" not in response.text

    response = await client.get(
        "/api/v1/admin/content/question-groups?page_size=101", headers=admin_auth_headers
    )

    assert response.status_code == 422

    response = await client.get(
        f"/api/v1/admin/content/stimuli/{data['id']}/versions", headers=admin_auth_headers
    )

    assert response.status_code == 200 and response.json()["total"] == 1


@pytest.mark.asyncio
async def test_new_management_api_is_admin_only(client, student_auth_headers, teacher_auth_headers):

    for headers in (student_auth_headers, teacher_auth_headers):
        response = await client.get("/api/v1/admin/content/question-groups", headers=headers)

        assert response.status_code == 403

        response = await client.get(
            f"/api/v1/admin/content/question-groups/{uuid.uuid4()}/preview", headers=headers
        )

        assert response.status_code == 403

    response = await client.get("/api/v1/admin/content/question-groups")

    assert response.status_code == 401


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "block_id,kind,revision,gap_id",
    [
        ("PRIVATE", "BLOCK", 2, None),
        ("PUBLIC", "GAP", 2, "missing_gap"),
        ("PUBLIC", "BLOCK", 999, None),
    ],
)
async def test_group_rejects_private_missing_and_mistyped_targets(
    db_session,
    block_id,
    kind,
    revision,
    gap_id,
):

    stimulus = await BankContentService.create_stimulus(
        db_session, AdminStimulusCreate(**stimulus_payload())
    )

    item = await question(db_session, stimulus)

    target = {
        "kind": kind,
        "stimulus": {"id": stimulus.external_id, "revision": revision},
        "block_id": block_id,
    }

    if gap_id:
        target["gap_id"] = gap_id

    item.bank_payload = {"targets": [target]}

    await db_session.flush()

    with pytest.raises(AppException) as invalid:
        await BankContentService.write_group(db_session, group_payload(stimulus, [item]))

    assert invalid.value.status_code == 422


@pytest.mark.asyncio
async def test_group_accepts_portable_target_and_rejects_incompatible_question_task(db_session):

    stimulus = await BankContentService.create_stimulus(
        db_session, AdminStimulusCreate(**stimulus_payload())
    )

    item = await question(db_session, stimulus)

    target = {
        "kind": "BLOCK",
        "stimulus": {"id": stimulus.external_id, "revision": 2},
        "block_id": "PUBLIC",
    }

    item.bank_payload = {"targets": [target]}

    await db_session.flush()

    group = await BankContentService.write_group(db_session, group_payload(stimulus, [item]))

    assert BankContentService.preview(group).questions[0].targets[0].block_id == "PUBLIC"

    listening = TaskType(code="bank_listening", name="Listening", modality="listening")

    db_session.add(listening)

    incompatible = await question(db_session, stimulus)

    incompatible.task_type_id = listening.id

    await db_session.flush()

    with pytest.raises(AppException) as invalid:
        await BankContentService.write_group(db_session, group_payload(stimulus, [incompatible]))

    assert invalid.value.code == "GROUP_TASK_INVALID"


@pytest.mark.asyncio
async def test_management_filters_only_current_group_members(db_session):

    stimulus = await BankContentService.create_stimulus(
        db_session, AdminStimulusCreate(**stimulus_payload())
    )

    first = await question(db_session, stimulus)

    second = await question(db_session, stimulus, "Nouvelle question")

    payload = group_payload(stimulus, [first])

    original = await BankContentService.write_group(db_session, payload)

    data = payload.model_dump()

    data.update(title="Activité musée", questions=[{"question_id": second.id}])

    await BankContentService.write_group(
        db_session, QuestionGroupUpdate(**data, expected_version=1), group_id=original.group_id
    )

    rows, total = await BankContentService.list_groups(db_session, 1, 10, question_id=first.id)

    assert total == 0 and rows == []

    rows, total = await BankContentService.list_groups(
        db_session,
        1,
        1,
        question_id=second.id,
        stimulus_id=stimulus.id,
        modality="reading",
        search="Activité musée",
    )

    assert total == 1 and rows[0].version == 2

    assert (await BankContentService.list_groups(db_session, 2, 1))[0] == []

    assert (await BankContentService.list_groups(db_session, 1, 10, modality="listening"))[1] == 0


@pytest.mark.asyncio
async def test_imported_choice_edits_preserve_ids_and_frozen_group(db_session):

    from app.modules.admin.schemas import AdminOptionCreate

    stimulus = await BankContentService.create_stimulus(
        db_session, AdminStimulusCreate(**stimulus_payload())
    )

    item = await question(db_session, stimulus)

    await db_session.refresh(item, ["options"])

    ids = {str(o.id): f"OPT:{i}" for i, o in enumerate(item.options)}

    item.response_type = "single_choice"

    item.scoring_payload = {
        "portable_bank_v2": {
            "option_ids": ids,
            "answer_key": {"correct_option_ids": [ids[str(item.options[0].id)]]},
        }
    }

    item.bank_payload = {
        "options": [
            {"option_id": ids[str(o.id)], "blocks": [], "stimulus_target": None}
            for o in item.options
        ]
    }

    frozen = await BankContentService.write_group(db_session, group_payload(stimulus, [item]))

    before = BankContentService.preview(frozen).model_dump(mode="json")

    old_ids = [o.id for o in item.options]

    changed = list(reversed(item.options))

    patch = AdminStandaloneQuestionUpdate(
        expected_version=1,
        options=[
            AdminOptionCreate(id=o.id, content=o.content + " modifié", is_correct=i == 0)
            for i, o in enumerate(changed)
        ],
    )

    updated = await AdminContentService.update_question(db_session, item.id, patch)

    assert [o.id for o in sorted(updated.options, key=lambda o: o.order_index)] == list(
        reversed(old_ids)
    )

    portable = updated.scoring_payload["portable_bank_v2"]

    assert portable["option_ids"] == ids

    assert portable["answer_key"]["correct_option_ids"] == [ids[str(changed[0].id)]]

    assert updated.bank_payload["answer_key"] == portable["answer_key"]

    assert BankContentService.preview(frozen).model_dump(mode="json") == before

    with pytest.raises(AppException) as invalid:
        await AdminContentService.update_question(
            db_session,
            item.id,
            AdminStandaloneQuestionUpdate(
                expected_version=updated.version,
                options=[AdminOptionCreate(id=uuid.uuid4(), content="Foreign option")],
            ),
        )

    assert invalid.value.code == "INVALID_OPTION_ID"


def test_public_response_config_drops_nested_metadata_and_answer_material():

    from app.modules.admin.bank_service import public_response_config

    config = public_response_config(
        "long_text",
        {
            "min_words": 80,
            "requirements": ["Décrivez votre projet."],
            "genre": {"answer_key": "SECRET"},
            "rubric": "SECRET",
            "answer_key": "SECRET",
        },
    )

    assert config == {"min_words": 80, "requirements": ["Décrivez votre projet."]}

    assert public_response_config("interaction", {"requirements": [{"secret": "SECRET"}]}) == {}


@pytest.mark.asyncio
async def test_private_asset_resolution_is_pinned_and_admin_only(
    db_session, client, admin_auth_headers, student_auth_headers, teacher_auth_headers
):

    from app.core.storage import get_storage
    from app.main import app
    from app.modules.admin.bank_asset_service import resolve_stimulus_assets
    from app.modules.assessments.bank_models import QuestionBankRevision

    payload = stimulus_payload()

    payload["student_presentation"]["asset_refs"] = [{"id": "CHART:TEST", "revision": 1}]

    stimulus = await BankContentService.create_stimulus(db_session, AdminStimulusCreate(**payload))

    media = MediaAsset(
        title="Private chart",
        filename="chart.svg",
        content_type="image/svg+xml",
        file_size=100,
        storage_object_key="private/DO_NOT_EXPOSE.svg",
        is_public=False,
    )

    db_session.add(media)

    await db_session.flush()

    db_session.add(
        QuestionBankAsset(external_id="CHART:TEST", source_revision=1, media_asset_id=media.id)
    )

    registry = QuestionBankRevision(
        entity_kind="assets",
        external_id="CHART:TEST",
        source_revision=1,
        content_hash="a" * 64,
        target_id=media.id,
        canonical_payload={
            "record": {
                "locator": {"kind": "PACKAGE", "path": "assets/chart.svg"},
                "source_metadata": {"SECRET": "PRIVATE"},
            }
        },
    )

    db_session.add(registry)

    await db_session.flush()

    storage = Mock()

    storage.generate_presigned_url.return_value = "https://storage.example/signed-chart?expires=300"

    app.dependency_overrides[get_storage] = lambda: storage

    try:
        route = f"/api/v1/admin/content/stimuli/{stimulus.id}/assets?version=1"

        response = await client.get(route, headers=admin_auth_headers)

        assert response.status_code == 200, response.text

        assert response.json()["items"] == [
            {
                "asset": {"id": "CHART:TEST", "revision": 1},
                "path": "assets/chart.svg",
                "url": storage.generate_presigned_url.return_value,
                "media_type": "image/svg+xml",
                "expires_in": 300,
            }
        ]

        assert "DO_NOT_EXPOSE" not in response.text and "SECRET" not in response.text

        storage.generate_presigned_url.assert_called_once_with(media.storage_object_key, 300)

        for headers in (student_auth_headers, teacher_auth_headers):
            assert (await client.get(route, headers=headers)).status_code == 403

        assert (await client.get(route)).status_code == 401

        await BankContentService.revise_stimulus(
            db_session,
            stimulus.id,
            StimulusPatch(
                expected_version=1,
                student_presentation={**payload["student_presentation"], "asset_refs": []},
            ),
        )

        assert (
            await resolve_stimulus_assets(db_session, storage, stimulus.id, 2, 1, 100)
        ).total == 0

        assert (
            await resolve_stimulus_assets(db_session, storage, stimulus.id, 1, 1, 100)
        ).total == 1

        media.is_public = True

        await db_session.flush()

        with pytest.raises(AppException) as unavailable:
            await resolve_stimulus_assets(db_session, storage, stimulus.id, 1, 1, 100)

        assert unavailable.value.code == "ASSET_UNAVAILABLE"

    finally:
        app.dependency_overrides.pop(get_storage, None)


@pytest.mark.asyncio
async def test_student_delivery_includes_comparison_documents_and_private_chart(
    db_session, client, test_student, student_auth_headers, teacher_auth_headers
):
    import datetime

    from app.core.storage import get_storage
    from app.main import app
    from app.modules.assessments.bank_models import QuestionBankRevision
    from app.modules.assessments.enums import AssessmentType, AttemptStatus
    from app.modules.assessments.models import (
        Assessment,
        AssessmentSection,
        AssessmentSectionQuestion,
        Attempt,
        Stimulus,
    )

    image = {
        "type": "image",
        "block_id": "chart",
        "audience": "CANDIDATE",
        "asset": {"id": "GRAPH:A", "revision": 1},
        "alternative_text": "Graphique A",
        "alternative_text_policy": "ASSISTIVE_ONLY",
    }
    docs = [
        Stimulus(
            title=f"Transport {letter}",
            content_hash=uuid.uuid4().hex,
            modality="reading",
            content_text=f"Transport {letter} : description.",
        )
        for letter in "ABCD"
    ]
    docs[1].content_blocks = [
        image,
        {
            **image,
            "block_id": "private",
            "audience": "REVIEW_ONLY",
            "alternative_text": "SECRET_GRAPH",
        },
    ]
    db_session.add_all(docs)
    await db_session.flush()
    item = await question(db_session, docs[0])
    group = group_payload(docs[0], [item])
    group.stimuli = [
        GroupStimulusInput(stimulus_id=doc.id, display_label=f"Document {letter}")
        for doc, letter in zip(docs, "ABCD", strict=True)
    ]
    await BankContentService.write_group(db_session, group)
    assessment = Assessment(
        title="Comparaison",
        assessment_type=AssessmentType.READING,
        duration_seconds=600,
        is_published=True,
    )
    db_session.add(assessment)
    await db_session.flush()
    section = AssessmentSection(assessment_id=assessment.id, title="Lecture", order_index=0)
    db_session.add(section)
    await db_session.flush()
    db_session.add(
        AssessmentSectionQuestion(
            assessment_section_id=section.id, question_id=item.id, order_index=0
        )
    )
    now = datetime.datetime.now(datetime.UTC)
    attempt = Attempt(
        assessment_id=assessment.id,
        user_id=test_student.id,
        status=AttemptStatus.STARTED,
        started_at=now,
        expires_at=now + datetime.timedelta(hours=1),
    )
    db_session.add(attempt)
    media = MediaAsset(
        title="Chart",
        filename="chart.svg",
        content_type="image/svg+xml",
        file_size=100,
        storage_object_key="private/SECRET_OBJECT.svg",
        is_public=False,
    )
    db_session.add(media)
    await db_session.flush()
    db_session.add(
        QuestionBankAsset(external_id="GRAPH:A", source_revision=1, media_asset_id=media.id)
    )
    db_session.add(
        QuestionBankRevision(
            entity_kind="assets",
            external_id="GRAPH:A",
            source_revision=1,
            content_hash="b" * 64,
            target_id=media.id,
            canonical_payload={
                "record": {"locator": {"kind": "PACKAGE", "path": "assets/chart.svg"}}
            },
        )
    )
    await db_session.commit()
    detail = await client.get(f"/api/v1/assessments/{assessment.id}", headers=student_auth_headers)
    assert detail.status_code == 200, detail.text
    public = detail.json()["sections"][0]["questions"][0]
    assert [doc["display_label"] for doc in public["documents"]] == [
        f"Document {letter}" for letter in "ABCD"
    ]
    assert public["documents"][1]["images"] == [
        {"asset": {"id": "GRAPH:A", "revision": 1}, "alt": "Graphique A", "caption": None}
    ]
    assert "SECRET" not in detail.text
    await BankContentService.revise_stimulus(
        db_session,
        docs[1].id,
        StimulusPatch(expected_version=1, content_text="A later editorial revision"),
    )
    await db_session.commit()
    frozen_detail = await client.get(
        f"/api/v1/assessments/{assessment.id}", headers=student_auth_headers
    )
    assert frozen_detail.json()["sections"][0]["questions"][0]["documents"] == public["documents"]
    storage = Mock()
    storage.generate_presigned_url.return_value = "https://storage.example/signed-chart"
    app.dependency_overrides[get_storage] = lambda: storage
    try:
        route = f"/api/v1/attempts/{attempt.id}/questions/{item.id}/assets"
        assets = await client.get(route, headers=student_auth_headers)
        assert assets.status_code == 200, assets.text
        assert assets.json()["total"] == 1
        assert assets.json()["items"][0]["asset"] == {"id": "GRAPH:A", "revision": 1}
        assert "SECRET" not in assets.text
        assert (await client.get(route, headers=teacher_auth_headers)).status_code == 403
    finally:
        app.dependency_overrides.pop(get_storage, None)


def test_inline_prompt_and_option_graphs_are_projected_without_private_blocks():
    from app.modules.assessments.candidate_context import question_context
    from app.modules.assessments.schemas import QuestionStudentResponse

    graph = {
        "type": "image",
        "block_id": "graph",
        "audience": "CANDIDATE",
        "asset": {"id": "GRAPH:B", "revision": 1},
        "alternative_text": "Graph B",
        "alternative_text_policy": "ASSISTIVE_ONLY",
    }
    private = {**graph, "audience": "REVIEW_ONLY", "asset": {"id": "SECRET_ASSET", "revision": 1}}
    question = QuestionStudentResponse(
        id=uuid.uuid4(),
        prompt="Compare the graphs",
        question_type=QuestionType.SINGLE_CHOICE,
        order_index=0,
        level="B1",
        difficulty=3,
        points=1,
    )
    result = question_context(
        question,
        snapshot={
            "bank_payload": {
                "prompt": [graph, private],
                "options": [{"source_label": "B", "blocks": [graph, private]}],
                "answer_key": {"SECRET": True},
            }
        },
    ).model_dump(mode="json")
    assert len(result["documents"]) == 2
    assert result["documents"][1]["display_label"] == "B"
    assert all(
        doc["images"] == [{"asset": graph["asset"], "alt": "Graph B", "caption": None}]
        for doc in result["documents"]
    )
    assert "SECRET" not in json.dumps(result)


@pytest.mark.asyncio
async def test_candidate_choice_image_resolves_even_with_missing_audio(db_session):
    from app.modules.admin.bank_asset_service import resolve_document_assets
    from app.modules.assessments.bank_models import QuestionBankRevision
    from app.modules.assessments.candidate_context import question_context
    from app.modules.assessments.schemas import QuestionStudentResponse

    image_ref = {"id": "CO:IMAGE:A", "revision": 2}
    audio_ref = {"id": "CO:AUDIO:PENDING", "revision": 1}
    option_id = uuid.uuid4()
    question = QuestionStudentResponse(
        id=uuid.uuid4(),
        prompt="Quel dessin correspond à la conversation ?",
        question_type=QuestionType.SINGLE_CHOICE,
        order_index=0,
        level="B1",
        difficulty=3,
        points=1,
        options=[{"id": option_id, "order_index": 0, "content": "[Image]"}],
    )
    snapshot = {
        "stimulus": {
            "id": str(uuid.uuid4()),
            "modality": "listening",
            "content_blocks": [
                {"type": "audio", "audience": "CANDIDATE", "asset": audio_ref},
                {"type": "paragraph", "audience": "REVIEW_ONLY", "text": "PRIVATE_TRANSCRIPT"},
            ],
        },
        "bank_payload": {
            "options": [
                {
                    "option_id": "OPTION_A",
                    "blocks": [
                        {
                            "type": "image",
                            "audience": "CANDIDATE",
                            "asset": image_ref,
                            "alternative_text": "PRIVATE_REVIEW",
                            "alternative_text_policy": "REVIEW_ONLY",
                        }
                    ],
                }
            ],
            "answer_key": {"SECRET": True},
        },
        "scoring_payload": {"portable_bank_v2": {"option_ids": {str(option_id): "OPTION_A"}}},
    }
    candidate = question_context(question, snapshot=snapshot)
    assert len(candidate.documents) == 1
    assert candidate.options[0].image.model_dump() == {
        "asset": image_ref,
        "alt": "Illustration du choix",
        "caption": None,
    }
    assert "PRIVATE" not in candidate.model_dump_json()
    assert "SECRET" not in candidate.model_dump_json()

    media = MediaAsset(
        title="Private answer",
        filename="answer.png",
        content_type="image/png",
        file_size=100,
        storage_object_key="private/answer.png",
        is_public=False,
    )
    db_session.add(media)
    await db_session.flush()
    binding = QuestionBankAsset(
        external_id=image_ref["id"], source_revision=2, media_asset_id=media.id
    )
    db_session.add(binding)
    await db_session.flush()
    db_session.add(
        QuestionBankRevision(
            entity_kind="assets",
            external_id=image_ref["id"],
            source_revision=2,
            content_hash="a" * 64,
            target_id=binding.id,
            canonical_payload={
                "record": {"locator": {"kind": "PACKAGE", "path": "assets/answer.png"}}
            },
        )
    )
    await db_session.flush()
    storage = Mock()
    storage.generate_presigned_url.return_value = "https://storage.example/signed-answer"
    response = await resolve_document_assets(db_session, storage, candidate, 1, 100)
    assert [a.asset.model_dump() for a in response.items] == [image_ref]
    storage.generate_presigned_url.assert_called_once_with(media.storage_object_key, 300)
