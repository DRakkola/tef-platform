"""Exercise the studio's isolated draft table without touching a deployed database."""

import importlib.util
import io
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect


def test_studio_migration_roundtrip_and_postgres_permissions():
    path = Path(__file__).parents[1] / "alembic/versions/0071_audio_studio.py"
    spec = importlib.util.spec_from_file_location("studio_migration", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    engine = create_engine("sqlite://")
    with engine.begin() as db, Operations.context(MigrationContext.configure(db)):
        module.upgrade()
        columns = inspect(db).get_columns("listening_studios")
        assert {c["name"] for c in columns} == {
            "stimulus_id",
            "revision",
            "version",
            "script",
            "resources",
        }
        module.downgrade()
        assert "listening_studios" not in inspect(db).get_table_names()
    engine.dispose()

    sql = io.StringIO()
    context = MigrationContext.configure(
        dialect_name="postgresql", opts={"as_sql": True, "output_buffer": sql}
    )
    with Operations.context(context):
        module.upgrade()
    ddl = sql.getvalue()
    assert "ENABLE ROW LEVEL SECURITY" in ddl
    assert "REVOKE ALL ON public.listening_studios FROM PUBLIC" in ddl
    assert "tef_private_runtime" in ddl and "tef_local_app" in ddl
