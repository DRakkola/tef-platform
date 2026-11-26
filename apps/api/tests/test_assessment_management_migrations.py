"""Round-trip authoring lineage and non-destructive versioned-answer migrations."""

import importlib.util
from pathlib import Path
from unittest.mock import patch

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations


def migration(name):
    path = Path(__file__).resolve().parents[1] / "alembic" / "versions" / name
    spec = importlib.util.spec_from_file_location("management_migration", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_lineage_migration_roundtrip_retains_assessment_rows():
    engine = sa.create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(
            sa.text("CREATE TABLE assessments (id CHAR(32) PRIMARY KEY, title TEXT)")
        )
        parent, child = "a" * 32, "b" * 32
        connection.execute(
            sa.text("INSERT INTO assessments VALUES (:id, 'Original')"), {"id": parent}
        )
        module = migration("0050_assessment_fork_lineage.py")
        with Operations.context(MigrationContext.configure(connection)):
            module.upgrade()
            connection.execute(
                sa.text(
                    "INSERT INTO assessments (id, title, forked_from_id) VALUES (:id, 'Draft', :parent)"
                ),
                {"id": child, "parent": parent},
            )
            assert (
                sa.inspect(connection).get_foreign_keys("assessments")[0]["referred_table"]
                == "assessments"
            )
            module.downgrade()
        assert connection.execute(sa.text("SELECT COUNT(*) FROM assessments")).scalar() == 2
        assert "forked_from_id" not in {
            column["name"] for column in sa.inspect(connection).get_columns("assessments")
        }


def test_option_identity_migration_does_not_erase_historical_answers():
    engine = sa.create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(sa.text("CREATE TABLE question_options (id CHAR(32) PRIMARY KEY)"))
        connection.execute(
            sa.text(
                "CREATE TABLE attempt_answers (id INTEGER PRIMARY KEY, selected_option_id CHAR(32), FOREIGN KEY (selected_option_id) REFERENCES question_options(id) ON DELETE SET NULL)"
            )
        )
        option = "a" * 32
        connection.execute(sa.text("INSERT INTO question_options VALUES (:id)"), {"id": option})
        connection.execute(sa.text("INSERT INTO attempt_answers VALUES (1, :id)"), {"id": option})
        module = migration("0051_versioned_answer_option_ids.py")
        with (
            Operations.context(MigrationContext.configure(connection)),
            patch.object(module.context, "is_offline_mode", return_value=False),
        ):
            module.upgrade()
            connection.execute(sa.text("DELETE FROM question_options"))
            assert (
                connection.execute(
                    sa.text("SELECT selected_option_id FROM attempt_answers")
                ).scalar()
                == option
            )
            with pytest.raises(RuntimeError, match="historical answers"):
                module.downgrade()
            # Restoring the referenced identity makes the reverse migration safe.
            connection.execute(sa.text("INSERT INTO question_options VALUES (:id)"), {"id": option})
            module.downgrade()
        assert sa.inspect(connection).get_foreign_keys("attempt_answers")
        assert (
            connection.execute(sa.text("SELECT selected_option_id FROM attempt_answers")).scalar()
            == option
        )


def test_navigation_migration_roundtrip_preserves_attempts_and_defaults_cursor():
    engine = sa.create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(sa.text("CREATE TABLE attempts (id INTEGER PRIMARY KEY, status TEXT)"))
        connection.execute(sa.text("INSERT INTO attempts VALUES (1, 'STARTED')"))
        module = migration("0052_attempt_navigation.py")
        with Operations.context(MigrationContext.configure(connection)):
            module.upgrade()
            assert (
                connection.execute(sa.text("SELECT current_question_index FROM attempts")).scalar()
                == 0
            )
            connection.execute(sa.text("UPDATE attempts SET current_question_index=3"))
            module.downgrade()
        assert connection.execute(sa.text("SELECT status FROM attempts")).scalar() == "STARTED"
