"""Exercise the actual migration, including preservation, downgrade and DB constraints."""

import importlib.util
import io
import json
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy.exc import IntegrityError

MIGRATION = Path(__file__).parents[1] / "alembic/versions/0048_question_bank_groups.py"


def migration(path=MIGRATION):
    spec = importlib.util.spec_from_file_location("bank_migration", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def legacy_database():
    engine = sa.create_engine("sqlite://")
    with engine.connect() as connection:
        connection.exec_driver_sql("PRAGMA foreign_keys=ON")
        for table in ("users", "questions", "task_types", "media_assets"):
            connection.exec_driver_sql(f"CREATE TABLE {table} (id TEXT PRIMARY KEY)")
        connection.exec_driver_sql(
            "CREATE TABLE question_versions (id TEXT PRIMARY KEY, question_id TEXT NOT NULL REFERENCES questions(id), version INTEGER NOT NULL)"
        )
        connection.exec_driver_sql("""CREATE TABLE stimuli (
            id TEXT PRIMARY KEY, title TEXT NOT NULL, modality TEXT NOT NULL,
            content_text TEXT, text_format TEXT NOT NULL, word_count INTEGER,
            register TEXT, media_url TEXT, source_citation TEXT, content_hash TEXT NOT NULL,
            created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL
        )""")
        connection.exec_driver_sql(
            "CREATE TABLE attempts (id TEXT PRIMARY KEY, preserved_payload TEXT)"
        )
        connection.exec_driver_sql("INSERT INTO users VALUES ('u1')")
        connection.exec_driver_sql("INSERT INTO questions VALUES ('q1')")
        connection.exec_driver_sql("INSERT INTO questions VALUES ('q2')")
        connection.exec_driver_sql("INSERT INTO question_versions VALUES ('qv1','q1',1)")
        connection.exec_driver_sql(
            "INSERT INTO stimuli VALUES ('s1','Original','reading','Original content','plain',2,NULL,NULL,'Original source','original-hash','2026-11-16','2026-11-16')"
        )
        connection.exec_driver_sql("INSERT INTO attempts VALUES ('attempt1','student-history')")
        connection.commit()
        yield connection
    engine.dispose()


def upgrade(connection):
    module = migration()
    assert module.down_revision == "0047_guest_sessions"
    with Operations.context(MigrationContext.configure(connection)):
        module.upgrade()


def test_actual_upgrade_backfills_and_downgrade_preserves_existing_data(legacy_database):
    connection = legacy_database
    before = connection.exec_driver_sql("SELECT * FROM stimuli").all()
    upgrade(connection)
    snapshot = json.loads(
        connection.exec_driver_sql("SELECT snapshot_payload FROM stimulus_versions").scalar_one()
    )
    assert snapshot["content_text"] == "Original content"
    assert snapshot["version"] == 1 and snapshot["student_presentation"] is None
    assert (
        connection.exec_driver_sql("SELECT preserved_payload FROM attempts").scalar_one()
        == "student-history"
    )
    assert connection.exec_driver_sql("SELECT COUNT(*) FROM questions").scalar_one() == 2
    for table in (
        "question_groups",
        "question_group_stimuli",
        "question_group_questions",
        "question_group_versions",
        "question_bank_sources",
        "question_bank_assets",
    ):
        assert table in sa.inspect(connection).get_table_names()
    with Operations.context(MigrationContext.configure(connection)):
        migration().downgrade()
    assert connection.exec_driver_sql("SELECT * FROM stimuli").all() == before
    assert (
        connection.exec_driver_sql("SELECT preserved_payload FROM attempts").scalar_one()
        == "student-history"
    )
    assert "question_groups" not in sa.inspect(connection).get_table_names()


def test_database_rejects_snapshot_mutation_and_preserves_account_unlinking(legacy_database):
    connection = legacy_database
    upgrade(connection)
    with pytest.raises(IntegrityError), connection.begin_nested():
        connection.exec_driver_sql("UPDATE stimulus_versions SET snapshot_payload='{}'")
    with pytest.raises(IntegrityError), connection.begin_nested():
        connection.exec_driver_sql("DELETE FROM stimulus_versions")
    connection.exec_driver_sql(
        "INSERT INTO question_bank_sources (id,external_id,source_revision,title,snapshot_payload,created_by_user_id,created_at) VALUES ('src1','SOURCE:1',1,'Source','{}','u1','2026-11-16')"
    )
    connection.exec_driver_sql("DELETE FROM users WHERE id='u1'")
    assert (
        connection.exec_driver_sql(
            "SELECT created_by_user_id FROM question_bank_sources"
        ).scalar_one()
        is None
    )
    assert (
        connection.exec_driver_sql("SELECT title FROM question_bank_sources").scalar_one()
        == "Source"
    )


def test_database_enforces_group_member_identity_order_and_snapshot_pinning(legacy_database):
    connection = legacy_database
    upgrade(connection)
    connection.exec_driver_sql("""INSERT INTO question_groups
        (id,title,modality,assembly_policy,classification,presentation,source_metadata,created_at,updated_at)
        VALUES ('g1','Group','reading','KEEP_TOGETHER','{}','{}','{}','2026-11-16','2026-11-16')""")
    connection.exec_driver_sql(
        "INSERT INTO question_group_questions VALUES ('m1','g1','q1','qv1',0)"
    )
    with pytest.raises(IntegrityError), connection.begin_nested():
        connection.exec_driver_sql(
            "INSERT INTO question_group_questions VALUES ('m2','g1','q2','qv1',1)"
        )
    with pytest.raises(IntegrityError), connection.begin_nested():
        connection.exec_driver_sql(
            "INSERT INTO question_group_questions VALUES ('m3','g1','q1','qv1',0)"
        )
    with pytest.raises(IntegrityError), connection.begin_nested():
        connection.exec_driver_sql("DELETE FROM question_versions WHERE id='qv1'")
    assert (
        connection.exec_driver_sql("SELECT COUNT(*) FROM question_group_questions").scalar_one()
        == 1
    )


def test_postgres_offline_migration_renders_without_a_connection():
    output = io.StringIO()
    context = MigrationContext.configure(
        dialect_name="postgresql", opts={"as_sql": True, "output_buffer": output}
    )
    with Operations.context(context):
        migration().upgrade()
    sql = output.getvalue()
    assert "CREATE TABLE question_group_stimuli" in sql
    assert "JSONB" in sql
    assert "fk_group_question_version_identity" in sql
    assert "gen_random_uuid()" in sql
    assert "reject_bank_snapshot_mutation" in sql
    assert "DROP TABLE" not in sql and "DELETE FROM attempts" not in sql


def test_import_registry_upgrade_immutability_and_downgrade(legacy_database):
    connection = legacy_database
    upgrade(connection)
    registry_migration = migration(MIGRATION.with_name("0049_question_bank_import_registry.py"))
    assert registry_migration.down_revision == "0048_question_bank_groups"
    with Operations.context(MigrationContext.configure(connection)):
        registry_migration.upgrade()
    connection.exec_driver_sql("""INSERT INTO question_bank_revisions
        (id,entity_kind,external_id,source_revision,content_hash,canonical_payload,target_id,created_by_user_id,created_at)
        VALUES ('r1','questions','Q:1',1,'hash','{}','q1','u1','2026-11-17')""")
    with pytest.raises(IntegrityError), connection.begin_nested():
        connection.exec_driver_sql("UPDATE question_bank_revisions SET content_hash='changed'")
    with pytest.raises(IntegrityError), connection.begin_nested():
        connection.exec_driver_sql("DELETE FROM question_bank_revisions")
    connection.exec_driver_sql("UPDATE question_bank_revisions SET created_by_user_id=NULL")
    with Operations.context(MigrationContext.configure(connection)):
        registry_migration.downgrade()
    assert "question_bank_revisions" not in sa.inspect(connection).get_table_names()
    assert connection.exec_driver_sql("SELECT COUNT(*) FROM stimulus_versions").scalar_one() == 1


def test_postgres_import_registry_ddl_reuses_immutable_trigger():
    output = io.StringIO()
    context = MigrationContext.configure(
        dialect_name="postgresql", opts={"as_sql": True, "output_buffer": output}
    )
    with Operations.context(context):
        migration(MIGRATION.with_name("0049_question_bank_import_registry.py")).upgrade()
    assert "uq_bank_revision_identity" in output.getvalue()
    assert "reject_bank_snapshot_mutation()" in output.getvalue()
