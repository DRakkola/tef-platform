"""Productive task revisions and compatibility with records before 0075."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import SimpleNamespace

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations

from app.modules.admin.schemas import AdminWritingTaskCreate, AdminWritingTaskUpdate
from app.modules.admin.service import AdminContentService
from app.modules.speaking import studio


def test_task_migration_preserves_unknown_legacy_metadata():
    path = Path(__file__).parents[1] / "alembic/versions/0075_task_metadata.py"
    spec = spec_from_file_location("task_metadata", path)
    migration = module_from_spec(spec)
    spec.loader.exec_module(migration)
    with (
        sa.create_engine("sqlite://").begin() as db,
        Operations.context(MigrationContext.configure(db)),
    ):
        for table in ("writing_tasks", "speaking_revisions"):
            db.exec_driver_sql(f"CREATE TABLE {table} (id CHAR(32) PRIMARY KEY)")
            db.exec_driver_sql(f"INSERT INTO {table} VALUES ('old')")
        for iteration in range(2):
            migration.upgrade()
            assert db.exec_driver_sql("SELECT id,evaluation_criteria FROM writing_tasks").one() == (
                "old",
                None,
            )
            assert db.exec_driver_sql(
                "SELECT id,rubric_revision_id FROM speaking_revisions"
            ).one() == ("old", None)
            assert (
                sa.inspect(db).get_foreign_keys("speaking_revisions")[0]["referred_table"]
                == "speaking_revisions"
            )
            if not iteration:
                migration.downgrade()
                for table in ("writing_tasks", "speaking_revisions"):
                    assert [c["name"] for c in sa.inspect(db).get_columns(table)] == ["id"]


@pytest.mark.asyncio
async def test_writing_publication_freezes_criteria(db_session, test_admin):
    task = await AdminContentService.create_writing_task(
        db_session,
        AdminWritingTaskCreate(
            title="Annonce",
            prompt="Rédigez une annonce.",
            status="published",
            evaluation_criteria=[{"name": "cohérence"}],
        ),
        test_admin.id,
    )
    await AdminContentService.update_writing_task(
        db_session,
        task.id,
        AdminWritingTaskUpdate(target_level="C1", evaluation_criteria=[{"name": "registre"}]),
        test_admin.id,
    )
    await AdminContentService.publish_writing_task(db_session, task.id, test_admin.id)
    latest, first = await AdminContentService.list_writing_task_versions(db_session, task.id)
    assert (first.version, first.task_type, first.level, first.evaluation_criteria) == (
        1,
        "section_a",
        "B2",
        [{"name": "cohérence"}],
    )
    assert (latest.version, latest.level, latest.evaluation_criteria) == (
        2,
        "C1",
        [{"name": "registre"}],
    )
    assert first.created_by_user_id == test_admin.id


@pytest.mark.asyncio
async def test_speaking_publication_pins_rubric(db_session, test_admin):
    async def publish(kind, data, **kwargs):
        return await studio.save(
            studio.Edit(kind=kind, publish=True, data=data, **kwargs), db_session, test_admin
        )

    rubric = await publish("rubric", {"title": "Grille", "scope": "initial"})
    scene = await publish(
        "scenario",
        {
            "title": "Annonce",
            "section": "section_b",
            "objective": "Convaincre",
            "document": "Texte",
            "rubric_id": rubric.item_id,
        },
    )
    await publish(
        "rubric", {"title": "Grille", "scope": "changed"}, version=1, item_id=rubric.item_id
    )
    data = await studio.snapshot(db_session, SimpleNamespace(id=scene.item_id), "practice")
    assert data["rubric_scope"] == "initial"
    assert data["rubric_revision_id"] == str(rubric.id)
    assert data["scenario_revision_id"] == str(scene.id)
    assert (data["section"], data["level"]) == ("section_b", "B2")
