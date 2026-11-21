"""Safe draft rollout, source-bound review proposals and isolated release browsing."""

import json
import uuid
from pathlib import Path
from unittest.mock import Mock

import pytest
import pytest_asyncio
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.exceptions import AppException
from app.modules.admin.bank_import_service import commit_import
from app.modules.admin.bank_package import prepare_bank
from app.modules.admin.bank_service import BankContentService
from app.modules.admin.diagnostic_proposals import fingerprint
from app.modules.admin.diagnostic_review import review_proposal
from app.modules.admin.diagnostic_staging import stage_diagnostic_catalog
from app.modules.admin.diagnostic_taxonomy import VERSION_ID
from app.modules.admin.enums import TaxonomyLifecycleStatus
from app.modules.admin.models import AuditEvent, TaxonomyVersion
from app.modules.admin.taxonomy_seeder import TaxonomySeeder
from app.modules.admin.taxonomy_service import TaxonomyService
from app.modules.assessments.bank_schemas import StimulusPatch
from app.modules.assessments.models import Question, QuestionSkillTag, Skill
from app.modules.users.models import User, UserRole


@pytest_asyncio.fixture
async def prepared_question(db_session, tmp_path, monkeypatch):
    await TaxonomySeeder.seed(db_session)
    actor = User(
        email=f"rollout-{uuid.uuid4().hex}@example.test", role=UserRole.ADMIN, is_active=True
    )
    db_session.add(actor)
    await db_session.commit()
    bank = json.loads(
        (Path(__file__).parent / "fixtures/portable_bank_v21.json").read_text(encoding="utf-8")
    )
    question = bank["questions"][0]
    old = question["id"]
    question["id"] = "USR:CE:001:Q:A:INITIAL:001"
    for group in bank["question_groups"]:
        for member in group["questions"]:
            if member["id"] == old:
                member["id"] = question["id"]
    path = tmp_path / "bank.json"
    path.write_text(json.dumps(bank), encoding="utf-8")
    package = prepare_bank(path)
    assert package.report.valid, package.report
    report = await commit_import(
        async_sessionmaker(db_session.bind, expire_on_commit=False), package, Mock(), actor.id
    )
    assert report.committed, report
    source = package.bank["questions"][0]
    manifest = {
        "questions": {
            source["id"]: {"revision": source["revision"], "sha256": fingerprint(source)}
        },
        "stimuli": {f"{s['id']}@{s['revision']}": fingerprint(s) for s in package.bank["stimuli"]},
    }
    monkeypatch.setattr("app.modules.admin.diagnostic_review.source_fingerprints", lambda: manifest)
    native = await db_session.scalar(select(Question).where(Question.external_id == source["id"]))
    return native.id, manifest


@pytest.mark.asyncio
async def test_stage_is_dry_by_default_atomic_idempotent_and_preserves_bank(
    db_session, prepared_question
):
    before = await db_session.scalar(select(func.count(Skill.id)))
    plan = await stage_diagnostic_catalog(db_session)
    assert plan["verified"] and not plan["committed"]
    assert await db_session.scalar(select(func.count(Skill.id))) == before
    report = await stage_diagnostic_catalog(db_session, apply=True)
    assert report["verified"] and report["committed"] and report["protected_records_unchanged"]
    assert report["skills"] == 232 and report["assessable_skills"] == 174
    assert report["before"]["question_skill_tags"]["count"] == 1
    assert report["before"]["question_versions"] == report["after"]["question_versions"]
    again = await stage_diagnostic_catalog(db_session, apply=True)
    assert again["verified"] and again["action"] == "reuse" and not again["committed"]
    assert (
        await db_session.scalar(
            select(func.count(AuditEvent.id)).where(
                AuditEvent.entity_type == "taxonomy_version",
                AuditEvent.entity_id == uuid.UUID(VERSION_ID),
            )
        )
        == 1
    )
    draft = await db_session.get(TaxonomyVersion, uuid.UUID(VERSION_ID))
    draft.name = "Edited by an author"
    await db_session.commit()
    with pytest.raises(AppException) as conflict:
        await stage_diagnostic_catalog(db_session, apply=True)
    assert conflict.value.code == "TAXONOMY_DRAFT_EDITED"


@pytest.mark.asyncio
async def test_source_proposal_is_read_only_pending_and_admin_only(
    db_session,
    prepared_question,
    client,
    admin_auth_headers,
    student_auth_headers,
    teacher_auth_headers,
):
    qid, _ = prepared_question
    await stage_diagnostic_catalog(db_session, apply=True)
    url = f"/api/v1/admin/taxonomy/questions/{qid}/proposal"
    response = await client.get(url, headers=admin_auth_headers)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["applicable"] and result["question_version"] == 1
    assert [t["weight"] for t in result["tags"]] == [0.8, 0.2]
    assert all(t["context"]["basis"] == "EDITORIAL_PROPOSAL" for t in result["tags"])
    assert result["reference"]["skill_tags"][0]["context"] is None
    assert await db_session.scalar(select(func.count(QuestionSkillTag.id))) == 1
    assert (await db_session.get(Question, qid)).version == 1
    assert (
        await db_session.get(TaxonomyVersion, uuid.UUID(VERSION_ID))
    ).status == TaxonomyLifecycleStatus.DRAFT
    for headers in (student_auth_headers, teacher_auth_headers):
        assert (await client.get(url, headers=headers)).status_code == 403
    assert (await client.get(url)).status_code == 401


@pytest.mark.asyncio
async def test_edited_question_or_manual_tags_are_not_overwritten(db_session, prepared_question):
    qid, _ = prepared_question
    await stage_diagnostic_catalog(db_session, apply=True)
    first = await review_proposal(db_session, qid)
    assert first.applicable
    question = await db_session.get(Question, qid)
    prompt = question.prompt
    question.prompt = "An author changed the statement"
    await db_session.flush()
    changed = await review_proposal(db_session, qid)
    assert not changed.applicable and changed.reasons
    question.prompt = prompt
    question.skill_tags[0].context = {"editor_note": "Preserve my selection"}
    await db_session.flush()
    manual = await review_proposal(db_session, qid)
    assert not manual.applicable
    assert "déjà" in " ".join(manual.reasons)
    assert question.skill_tags[0].context == {"editor_note": "Preserve my selection"}


@pytest.mark.asyncio
async def test_changed_document_and_changed_source_fail_closed(db_session, prepared_question):
    qid, manifest = prepared_question
    await stage_diagnostic_catalog(db_session, apply=True)
    first = await review_proposal(db_session, qid)
    assert first.applicable
    question = await db_session.get(Question, qid)
    await BankContentService.revise_stimulus(
        db_session,
        question.stimulus_id,
        StimulusPatch(expected_version=1, title="Changed document title"),
    )
    result = await review_proposal(db_session, qid)
    assert not result.applicable and "document" in " ".join(result.reasons)
    manifest["questions"][question.external_id]["sha256"] = "0" * 64
    with pytest.raises(AppException) as mismatch:
        await review_proposal(db_session, qid)
    assert mismatch.value.code == "PROPOSAL_SOURCE_MISMATCH"


@pytest.mark.asyncio
async def test_draft_browsing_and_metrics_do_not_mix_versions(db_session, prepared_question):
    await stage_diagnostic_catalog(db_session, apply=True)
    active = await TaxonomyService.get_metadata(db_session)
    draft = await TaxonomyService.get_metadata(db_session, uuid.UUID(VERSION_ID))
    assert active.metrics.total_skills == 57
    assert draft.metrics.total_skills == 232
    assert draft.selected_version.status == TaxonomyLifecycleStatus.DRAFT
    assert draft.active_version.version == "v1" and draft.active_version.skill_count == 57
    current = await TaxonomyService.list_skills(db_session, page_size=100)
    proposed = await TaxonomyService.list_skills(
        db_session, page_size=100, version_id=uuid.UUID(VERSION_ID), modality="reading"
    )
    assert current.total == 57 and proposed.total > 100
    from app.modules.admin.service import AdminContentService

    legacy = await AdminContentService.list_skills(db_session)
    assert all(row.taxonomy_version_id != uuid.UUID(VERSION_ID) for row, _ in legacy)
    assert all(row.taxonomy_version_id == uuid.UUID(VERSION_ID) for row in proposed.items)
    assert (
        TaxonomyService.validate_canonical_code("pronoun_usage.direct_object")
        == "pronoun_usage.direct_object"
    )
    with pytest.raises(AppException):
        TaxonomyService.validate_canonical_code("pronoun..object")


@pytest.mark.asyncio
async def test_staging_rolls_back_if_a_protected_record_changes(
    db_session, prepared_question, monkeypatch
):
    qid, _ = prepared_question
    question = await db_session.get(Question, qid)
    prompt = question.prompt
    original = TaxonomySeeder.seed

    async def unexpected_change(db, *args, **kwargs):
        result = await original(db, *args, **kwargs)
        q = await db.get(Question, qid)
        q.prompt = "Unexpected protected change"
        await db.flush()
        return result

    monkeypatch.setattr(TaxonomySeeder, "seed", unexpected_change)
    report = await stage_diagnostic_catalog(db_session, apply=True)
    assert not report["verified"] and not report["committed"]
    assert await db_session.get(TaxonomyVersion, uuid.UUID(VERSION_ID)) is None
    assert (await db_session.get(Question, qid)).prompt == prompt


@pytest.mark.asyncio
async def test_new_release_cannot_be_tagged_through_legacy_weighting(db_session, prepared_question):
    from app.modules.admin.tagging_service import TaggingValidationEngine

    await stage_diagnostic_catalog(db_session, apply=True)
    leaf = await db_session.scalar(
        select(Skill).where(
            Skill.taxonomy_version_id == uuid.UUID(VERSION_ID),
            Skill.code == "pronoun_usage.direct_object",
        )
    )
    _, issues = await TaggingValidationEngine.audit_skill_tags(
        db_session, [{"skill_id": leaf.id, "role": "primary", "weight": 1}]
    )
    assert "DIAGNOSTIC_MODEL_REQUIRED" in {issue["code"] for issue in issues}


@pytest.mark.asyncio
async def test_bulk_confirmation_is_explicit_audited_and_history_preserving(
    db_session, prepared_question
):
    from app.modules.admin.diagnostic_confirmation import confirm_proposed_targets

    qid, _ = prepared_question
    await stage_diagnostic_catalog(db_session, apply=True)
    actor = await db_session.scalar(select(User.id).where(User.role == UserRole.ADMIN))
    plan = await confirm_proposed_targets(db_session, actor)
    assert (
        plan["questions_to_confirm"] == 1
        and plan["targets_to_confirm"] == 2
        and not plan["committed"]
    )
    assert await db_session.scalar(select(func.count(QuestionSkillTag.id))) == 1
    result = await confirm_proposed_targets(db_session, actor, apply=True)
    assert result["committed"] and result["verified"] and result["protected_records_unchanged"]
    rows = (await db_session.scalars(select(QuestionSkillTag))).all()
    assert len(rows) == 2 and sum(t.weight for t in rows) == 1
    assert all(
        t.context["basis"] == "REVIEWED" and t.context["confirmation_method"] == "USER_BULK"
        for t in rows
    )
    assert (await db_session.get(Question, qid)).version == 2
    assert (
        await db_session.get(TaxonomyVersion, uuid.UUID(VERSION_ID))
    ).status == TaxonomyLifecycleStatus.DRAFT
    repeat = await confirm_proposed_targets(db_session, actor, apply=True)
    assert (
        repeat["already_confirmed"] == 1
        and repeat["questions_to_confirm"] == 0
        and not repeat["committed"]
    )
    events = (
        await db_session.scalars(
            select(AuditEvent).where(AuditEvent.action == "confirm_taxonomy_targets")
        )
    ).all()
    assert len(events) == 1 and events[0].payload["independent_item_review"] is False


@pytest.mark.asyncio
async def test_bulk_confirmation_preserves_manual_edits_and_rejects_non_admins(
    db_session, prepared_question
):
    from app.modules.admin.diagnostic_confirmation import confirm_proposed_targets

    qid, _ = prepared_question
    await stage_diagnostic_catalog(db_session, apply=True)
    actor = await db_session.scalar(select(User.id).where(User.role == UserRole.ADMIN))
    question = await db_session.get(Question, qid)
    question.prompt = "Manual statement"
    await db_session.flush()
    report = await confirm_proposed_targets(db_session, actor, apply=True)
    assert report["questions_to_confirm"] == 0 and len(report["protected_manual_edits"]) == 1
    assert await db_session.scalar(select(func.count(QuestionSkillTag.id))) == 1
    student = User(email="confirm-student@example.test", role=UserRole.STUDENT, is_active=True)
    db_session.add(student)
    await db_session.flush()
    with pytest.raises(AppException) as denied:
        await confirm_proposed_targets(db_session, student.id, apply=True)
    assert denied.value.status_code == 403


@pytest.mark.asyncio
async def test_bulk_confirmation_rolls_back_on_verification_failure(
    db_session, prepared_question, monkeypatch
):
    import app.modules.admin.diagnostic_confirmation as module

    qid, _ = prepared_question
    await stage_diagnostic_catalog(db_session, apply=True)
    actor = await db_session.scalar(select(User.id).where(User.role == UserRole.ADMIN))
    snapshot = module.confirmation_snapshot
    calls = 0

    async def invalid_after(*args, **kwargs):
        nonlocal calls
        value = await snapshot(*args, **kwargs)
        calls += 1
        if calls == 2:
            value["question_content"] = {"sha256": "mismatch", "count": 1}
        return value

    monkeypatch.setattr(module, "confirmation_snapshot", invalid_after)
    with pytest.raises(AppException) as failure:
        await module.confirm_proposed_targets(db_session, actor, apply=True)
    assert failure.value.code == "CONFIRMATION_INVARIANT_FAILED"
    assert await db_session.scalar(select(func.count(QuestionSkillTag.id))) == 1
    assert (await db_session.get(Question, qid)).version == 1
