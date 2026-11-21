"""Real importer transactions with isolated SQLite and private in-memory object storage."""

import copy
import hashlib
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlalchemy.ext.asyncio.session import AsyncSessionTransaction

from app.modules.admin.bank_contract.validator import walk
from app.modules.admin.bank_import_service import commit_import, database_dry_run
from app.modules.admin.bank_package import ImportIssue, ImportReport, prepare_bank
from app.modules.admin.bank_service import BankContentService
from app.modules.admin.models import QuestionVersion
from app.modules.admin.taxonomy_seeder import TaxonomySeeder
from app.modules.assessments.bank_models import QuestionBankRevision, QuestionGroupVersion
from app.modules.assessments.models import Question, QuestionOption
from app.modules.users.models import User, UserRole

FIXTURE = Path(__file__).parent / "fixtures/portable_bank_v21.json"


def bank():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def prepare(tmp_path, value=None):
    path = tmp_path / "bank.json"
    path.write_text(json.dumps(value or bank(), ensure_ascii=False), encoding="utf-8")
    return prepare_bank(path)


class MemoryStorage:
    def __init__(self):
        self.files = {}
        self.uploads = 0

    def upload_file(self, stream, mime, folder="general", file_extension="", filename=None):
        self.uploads += 1
        key = f"{folder}/{uuid.uuid4()}.{file_extension}"
        self.files[key] = stream.read()
        return key

    def download_file(self, key):
        return self.files[key]

    def delete_file(self, key):
        del self.files[key]
        return True


async def setup(db):
    await TaxonomySeeder.seed(db)
    actor = User(
        email=f"import-{uuid.uuid4().hex}@example.com", role=UserRole.ADMIN, is_active=True
    )
    db.add(actor)
    await db.commit()
    return async_sessionmaker(db.bind, expire_on_commit=False), actor.id


def with_asset(tmp_path):
    value = bank()
    svg = b'<svg xmlns="http://www.w3.org/2000/svg" width="100" height="80"><rect width="100" height="80" fill="white"/></svg>'
    (tmp_path / "assets").mkdir(exist_ok=True)
    (tmp_path / "assets/chart.svg").write_bytes(svg)
    stimulus = value["stimuli"][0]
    value["assets"] = [
        {
            "id": "ASSET:CHART",
            "revision": 1,
            "provenance": copy.deepcopy(stimulus["provenance"]),
            "review": copy.deepcopy(stimulus["review"]),
            "source_metadata": {},
            "kind": "IMAGE",
            "media_type": "image/svg+xml",
            "locator": {"kind": "PACKAGE", "path": "assets/chart.svg"},
            "sha256": hashlib.sha256(svg).hexdigest(),
            "byte_size": len(svg),
            "duration_ms": None,
            "width_px": 100,
            "height_px": 80,
        }
    ]
    return value


def test_offline_dry_run_requires_no_services_and_keeps_drafts_pending(tmp_path):
    prepared = prepare(tmp_path)
    assert prepared.report.valid, prepared.report
    assert not prepared.report.committed and not prepared.report.database_checked
    assert prepared.report.counts["questions"] == 1
    assert prepared.report.warnings > 0


@pytest.mark.asyncio
async def test_database_dry_run_does_not_write_or_upload(db_session, tmp_path):
    factory, _actor = await setup(db_session)
    report = await database_dry_run(factory, prepare(tmp_path))
    assert report.valid and report.database_checked and not report.committed
    assert report.actions["questions"] == {"create": 1}
    assert await db_session.scalar(select(func.count(Question.id))) == 0
    assert await db_session.scalar(select(func.count(QuestionBankRevision.id))) == 0


@pytest.mark.asyncio
async def test_commit_is_draft_private_and_reimport_is_noop(db_session, tmp_path):
    factory, actor = await setup(db_session)
    prepared = prepare(tmp_path, with_asset(tmp_path))
    storage = MemoryStorage()
    report = await commit_import(factory, prepared, storage, actor)
    assert report.valid and report.committed, report
    item = await db_session.scalar(select(Question))
    assert item.status == "draft" and not item.is_live_delivered
    assert item.bank_payload["id"] == prepared.bank["questions"][0]["id"]
    options = (await db_session.scalars(select(QuestionOption))).all()
    assert sum(o.is_correct for o in options) == 1
    frozen = await db_session.scalar(select(QuestionGroupVersion))
    preview = BankContentService.preview(frozen).model_dump(mode="json")
    assert "answer_key" not in json.dumps(preview) and "bank_payload" not in json.dumps(preview)
    before = await db_session.scalar(select(func.count(QuestionBankRevision.id)))
    second = await commit_import(factory, prepared, storage, actor)
    assert second.committed and second.actions["questions"] == {"reuse": 1}, second
    assert await db_session.scalar(select(func.count(QuestionBankRevision.id))) == before
    assert storage.uploads == 1


@pytest.mark.asyncio
async def test_all_nine_response_types_import_with_rubrics_and_stable_snapshots(db_session):
    factory, actor = await setup(db_session)
    package = prepare_bank(FIXTURE.with_name("portable_bank_all_responses_v21.json"))
    report = await commit_import(factory, package, MemoryStorage(), actor)
    assert report.committed, report
    items = (await db_session.scalars(select(Question))).all()
    assert len({q.response_type for q in items}) == 9
    assert all(q.status == "draft" and q.scoring_payload["portable_bank_v2"] for q in items)
    assert (
        await db_session.scalar(
            select(func.count(QuestionBankRevision.id)).where(
                QuestionBankRevision.entity_kind == "rubrics"
            )
        )
        == 2
    )


@pytest.mark.asyncio
async def test_commit_acknowledgement_loss_never_deletes_committed_assets(db_session, tmp_path):
    factory, actor = await setup(db_session)
    storage = MemoryStorage()
    original_exit = AsyncSessionTransaction.__aexit__

    async def lost_ack(transaction, *args):
        await original_exit(transaction, *args)
        raise ConnectionError("acknowledgement lost after durable commit")

    with patch.object(AsyncSessionTransaction, "__aexit__", lost_ack):
        report = await commit_import(
            factory, prepare(tmp_path, with_asset(tmp_path)), storage, actor
        )
    assert report.committed and report.transaction_outcome == "committed", report
    assert report.issue_counts["COMMIT_ACKNOWLEDGEMENT_LOST"] == 1
    assert len(storage.files) == 1


def test_cli_offline_mode_ignores_invalid_database_configuration(tmp_path):
    path = tmp_path / "bank.json"
    path.write_text(FIXTURE.read_text(encoding="utf-8"), encoding="utf-8")
    env = {**os.environ, "DATABASE_URL": "invalid-database-url"}
    result = subprocess.run(
        [sys.executable, "-m", "app.cli.import_question_bank", str(path)],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["valid"] and not report["database_checked"] and not report["committed"]


@pytest.mark.asyncio
async def test_conflicting_revision_rejected_without_partial_writes(db_session, tmp_path):
    factory, actor = await setup(db_session)
    first = prepare(tmp_path)
    assert (await commit_import(factory, first, MemoryStorage(), actor)).committed
    value = bank()
    value["questions"][0]["prompt"][0]["runs"][0]["text"] = "Une modification contradictoire."
    report = await commit_import(factory, prepare(tmp_path, value), MemoryStorage(), actor)
    assert not report.committed and report.issue_counts["REVISION_CONFLICT"] == 1
    assert await db_session.scalar(select(func.count(Question.id))) == 1


@pytest.mark.asyncio
async def test_new_revision_preserves_old_preview_and_blocks_local_edits(db_session, tmp_path):
    factory, actor = await setup(db_session)
    assert (await commit_import(factory, prepare(tmp_path), MemoryStorage(), actor)).committed
    old = await db_session.scalar(select(QuestionGroupVersion))
    before = BankContentService.preview(old).model_dump(mode="json")
    value = bank()
    value["questions"][0]["revision"] = 2
    value["questions"][0]["prompt"][0]["runs"][0]["text"] = "Nouvelle question."
    value["question_groups"][0]["revision"] = 2
    value["question_groups"][0]["questions"][0]["revision"] = 2
    result = await commit_import(factory, prepare(tmp_path, value), MemoryStorage(), actor)
    assert result.committed, result
    assert BankContentService.preview(old).model_dump(mode="json") == before
    item = await db_session.scalar(select(Question).execution_options(populate_existing=True))
    assert item.version == 2 and item.prompt == "Nouvelle question."
    item.prompt = "Local editor change"
    await db_session.commit()
    value["questions"][0]["revision"] = 3
    value["question_groups"][0]["revision"] = 3
    value["question_groups"][0]["questions"][0]["revision"] = 3
    result = await commit_import(factory, prepare(tmp_path, value), MemoryStorage(), actor)
    assert not result.committed and "LOCAL_EDIT_CONFLICT" in result.issue_counts


@pytest.mark.asyncio
async def test_multiple_revisions_pin_each_historical_question_to_its_document(
    db_session, tmp_path
):
    factory, actor = await setup(db_session)
    value = bank()
    stimulus = copy.deepcopy(value["stimuli"][0])
    stimulus.update(revision=2, editorial_title="Document version 2")
    item = copy.deepcopy(value["questions"][0])
    item["revision"] = 2
    for _path, reference in walk(item):
        if (
            isinstance(reference, dict)
            and reference.get("id") == stimulus["id"]
            and "revision" in reference
        ):
            reference["revision"] = 2
    group = copy.deepcopy(value["question_groups"][0])
    group["revision"] = 2
    group["questions"][0]["revision"] = 2
    group["stimuli"][0]["stimulus"]["revision"] = 2
    value["stimuli"].append(stimulus)
    value["questions"].append(item)
    value["question_groups"].append(group)
    report = await commit_import(factory, prepare(tmp_path, value), MemoryStorage(), actor)
    assert report.committed, report
    versions = (
        await db_session.scalars(select(QuestionVersion).order_by(QuestionVersion.version))
    ).all()
    assert versions[0].snapshot_payload["stimulus"]["version"] == 1
    assert versions[1].snapshot_payload["stimulus"]["version"] == 2
    assert versions[0].snapshot_payload["stimulus"]["title"] != "Document version 2"
    assert versions[1].snapshot_payload["stimulus"]["title"] == "Document version 2"


@pytest.mark.asyncio
async def test_late_failure_rolls_back_rows_and_cleans_uploaded_objects(db_session, tmp_path):
    factory, actor = await setup(db_session)
    prepared = prepare(tmp_path, with_asset(tmp_path))
    storage = MemoryStorage()
    with patch.object(
        BankContentService, "write_group", side_effect=RuntimeError("injected failure")
    ):
        report = await commit_import(factory, prepared, storage, actor)
    assert not report.committed and not report.valid
    assert storage.uploads == 1 and not storage.files
    assert await db_session.scalar(select(func.count(Question.id))) == 0
    assert await db_session.scalar(select(func.count(QuestionBankRevision.id))) == 0


@pytest.mark.asyncio
async def test_commit_requires_admin_and_active_taxonomy(db_session, tmp_path):
    factory = async_sessionmaker(db_session.bind, expire_on_commit=False)
    report = await database_dry_run(factory, prepare(tmp_path))
    assert not report.valid and "TAXONOMY_UNAVAILABLE" in report.issue_counts
    storage = Mock()
    report = await commit_import(factory, prepare(tmp_path), storage, uuid.uuid4())
    assert not report.committed and "FORBIDDEN" in report.issue_counts
    storage.upload_file.assert_not_called()


@pytest.mark.parametrize(
    "malicious", ["../outside.svg", "C:/secret.svg", "assets/%2e%2e/secret.svg"]
)
def test_package_paths_are_confined(tmp_path, malicious):
    value = with_asset(tmp_path)
    value["assets"][0]["locator"]["path"] = malicious
    assert not prepare(tmp_path, value).report.valid


@pytest.mark.parametrize(
    "content",
    [
        '<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
        '<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)"/>',
        '<!DOCTYPE svg [<!ENTITY x "secret">]><svg xmlns="http://www.w3.org/2000/svg"/>',
    ],
)
def test_svg_active_content_is_rejected(tmp_path, content):
    value = with_asset(tmp_path)
    raw = content.encode()
    (tmp_path / "assets/chart.svg").write_bytes(raw)
    value["assets"][0].update(sha256=hashlib.sha256(raw).hexdigest(), byte_size=len(raw))
    assert not prepare(tmp_path, value).report.valid


def test_errors_remain_visible_after_warning_report_limit():
    report = ImportReport()
    for _ in range(600):
        report.add(ImportIssue(code="PENDING", path="/", message="Pending", severity="WARNING"))
    report.add(ImportIssue(code="CONFLICT", path="/", message="Conflict"))
    assert report.errors == 1 and report.warnings == 600 and report.issues_truncated
    assert any(i.code == "CONFLICT" for i in report.issues)


@pytest.mark.parametrize("raw", ['{"id":1,"id":2}', '{"x":NaN}', "[]"])
def test_strict_json_loading(tmp_path, raw):
    path = tmp_path / "bank.json"
    path.write_text(raw)
    assert not prepare_bank(path).report.valid


def test_packaged_contract_matches_documented_version():
    from app.modules.admin.bank_contract.validator import ROOT

    documented = Path(__file__).parents[3] / "docs/data-standard/v2.1"
    for filename in ("bank.schema.json", "catalog.json"):
        assert json.loads((ROOT / filename).read_text(encoding="utf-8")) == json.loads(
            (documented / filename).read_text(encoding="utf-8")
        )


@pytest.mark.asyncio
async def test_missing_reused_asset_is_reported_without_new_uploads(db_session, tmp_path):
    factory, actor = await setup(db_session)
    package = prepare(tmp_path, with_asset(tmp_path))
    storage = MemoryStorage()
    assert (await commit_import(factory, package, storage, actor)).committed
    storage.files.clear()
    report = await commit_import(factory, package, storage, actor)
    assert not report.committed and "ASSET_UNAVAILABLE" in report.issue_counts
    assert storage.uploads == 1


@pytest.mark.asyncio
async def test_reimport_cannot_silently_change_registered_task_mapping(db_session, tmp_path):
    factory, actor = await setup(db_session)
    assert (await commit_import(factory, prepare(tmp_path), MemoryStorage(), actor)).committed
    changed = prepare_bank(
        tmp_path / "bank.json", task_map={"CE_DAILY_DOCUMENT": "administrative_document"}
    )
    assert changed.report.valid, changed.report
    report = await database_dry_run(factory, changed)
    assert not report.valid and "PROJECTION_MAPPING_CONFLICT" in report.issue_counts
