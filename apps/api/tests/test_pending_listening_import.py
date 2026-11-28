"""Pending audio can stage linked drafts without creating imaginary recordings."""

import copy
import json
import uuid
from unittest.mock import Mock

import pytest
from sqlalchemy import func, select

from app.core.config import settings
from app.modules.admin import listening_service
from app.modules.admin.bank_import_service import commit_import
from app.modules.admin.bank_package import prepare_bank
from app.modules.admin.enums import TaxonomyLifecycleStatus
from app.modules.admin.listening_schemas import AudioGenerationRequest
from app.modules.admin.models import MediaAsset, TaxonomyVersion
from app.modules.assessments.bank_models import QuestionGroup, QuestionGroupVersion
from app.modules.assessments.models import Question, Stimulus
from tests.test_bank_importer import MemoryStorage, bank, setup
from tests.test_listening_authoring import wav_bytes


def pending_bank():
    value = bank()
    stimulus = value["stimuli"][0]
    asset = {"id": "AUDIO:PENDING", "revision": 1}
    value["assets"] = [
        {
            **asset,
            "provenance": copy.deepcopy(stimulus["provenance"]),
            "review": copy.deepcopy(stimulus["review"]),
            "source_metadata": {},
            "kind": "AUDIO",
            "media_type": "audio/wav",
            "locator": None,
            "sha256": None,
            "byte_size": None,
            "duration_ms": None,
            "width_px": None,
            "height_px": None,
        }
    ]
    stimulus.update(
        content_type="AUDIO", content_subtype="OPINION_STATEMENT", student_presentation=None
    )
    stimulus["blocks"][0]["audience"] = "REVIEW_ONLY"
    stimulus["blocks"].insert(
        0,
        {
            "type": "audio",
            "block_id": "AUDIO",
            "audience": "CANDIDATE",
            "asset": asset,
            "segment": None,
        },
    )
    target = {
        "kind": "BLOCK",
        "stimulus": {"id": stimulus["id"], "revision": 1},
        "block_id": "AUDIO",
    }
    question = value["questions"][0]
    question.update(format_code="PRACTICE_SINGLE_CHOICE", targets=[target])
    question["metadata"]["skill_tags"] = [{"code": "identify_main_idea", "role": "PRIMARY"}]
    question["metadata"]["additional_metadata"]["skill_weights"] = {"identify_main_idea": 1.0}
    group = value["question_groups"][0]
    group.update(mode="PRACTICE_EXTENSION", profile_code=None)
    group["classification"].update(module_code="CO", task_code="CO_RADIO_INTERVIEW")
    group["presentation"] = {
        "playback_events": [
            {
                "event_id": "AUDIO",
                "audio_target": target,
                "question_refs": group["questions"],
                "preview_ms": None,
                "response_ms": None,
                "timing_basis": "UNKNOWN",
                "timing_source_refs": [],
            }
        ]
    }
    return value


def write(tmp_path, value):
    path = tmp_path / "pending.bank.json"
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
    return path


def test_pending_audio_requires_explicit_option_and_never_masks_missing_declared_files(tmp_path):
    value = pending_bank()
    path = write(tmp_path, value)
    assert not prepare_bank(path).report.valid
    prepared = prepare_bank(path, allow_pending_audio=True)
    assert prepared.report.valid, prepared.report
    assert prepared.pending_audio_assets == {("AUDIO:PENDING", 1)}
    assert not prepared.assets
    value["assets"][0]["locator"] = {"kind": "PACKAGE", "path": "assets/missing.wav"}
    assert not prepare_bank(write(tmp_path, value), allow_pending_audio=True).report.valid


@pytest.mark.asyncio
async def test_pending_audio_import_creates_linked_drafts_and_is_idempotent(db_session, tmp_path):
    factory, actor = await setup(db_session)
    prepared = prepare_bank(write(tmp_path, pending_bank()), allow_pending_audio=True)
    storage = MemoryStorage()
    report = await commit_import(factory, prepared, storage, actor)
    assert report.committed, report
    question = await db_session.scalar(select(Question))
    stimulus = await db_session.scalar(select(Stimulus))
    assert question.stimulus_id == stimulus.id
    assert stimulus.modality == "listening" and question.status == "draft"
    assert not question.is_live_delivered
    assert await db_session.scalar(select(func.count()).select_from(MediaAsset)) == 0
    assert storage.uploads == 0
    assert report.actions["assets"] == {"defer": 1}
    repeat = await commit_import(factory, prepared, storage, actor)
    assert repeat.committed, repeat
    assert await db_session.scalar(select(func.count()).select_from(Question)) == 1


@pytest.mark.asyncio
async def test_retired_source_taxonomy_is_preserved_only_for_explicit_pending_audio_drafts(
    db_session, tmp_path
):
    factory, actor = await setup(db_session)
    taxonomy = await db_session.get(
        TaxonomyVersion, uuid.UUID("00000000-0000-4000-a000-000000000001")
    )
    taxonomy.status = TaxonomyLifecycleStatus.DEPRECATED
    await db_session.commit()
    prepared = prepare_bank(write(tmp_path, pending_bank()), allow_pending_audio=True)
    report = await commit_import(factory, prepared, MemoryStorage(), actor)
    assert report.committed, report
    assert "ARCHIVED_SOURCE_TAXONOMY" in report.issue_counts


@pytest.mark.asyncio
async def test_generation_updates_both_linked_questions_and_their_draft_group(
    db_session, tmp_path, monkeypatch
):
    factory, actor = await setup(db_session)
    value = pending_bank()
    second = copy.deepcopy(value["questions"][0])
    second["id"] = "Q:SECOND"
    second["prompt"][0]["runs"][0]["text"] = "Quelle est l'information principale ?"
    value["questions"].append(second)
    value["question_groups"][0]["questions"].append({"id": second["id"], "revision": 1})
    storage = MemoryStorage()
    report = await commit_import(
        factory, prepare_bank(write(tmp_path, value), allow_pending_audio=True), storage, actor
    )
    assert report.committed, report
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(
        listening_service, "synthesize_speech", Mock(return_value=(wav_bytes(), 1.0))
    )
    document = await db_session.scalar(select(Stimulus))
    job, _ = await listening_service.queue_audio(
        db_session, document.id, AudioGenerationRequest(expected_version=1), actor
    )
    result = await listening_service.run_audio_job(db_session, job.id, storage)
    assert result.status == "succeeded", result.error_message
    questions = list((await db_session.scalars(select(Question))).all())
    assert len(questions) == 2
    assert all(
        q.stimulus_id == document.id and q.version == 2 and q.status == "draft" for q in questions
    )
    group = await db_session.scalar(select(QuestionGroup))
    assert group.version == 2
    versions = list(
        (
            await db_session.scalars(
                select(QuestionGroupVersion).order_by(QuestionGroupVersion.version)
            )
        ).all()
    )
    assert len(versions) == 2
    assert versions[0].snapshot_payload["stimuli"][0]["version"] == 1
    assert versions[1].snapshot_payload["stimuli"][0]["version"] == 2
    assert all(member["version"] == 2 for member in versions[1].snapshot_payload["questions"])
