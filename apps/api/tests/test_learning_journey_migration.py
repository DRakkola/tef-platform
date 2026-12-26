import json

"""Frozen migration coverage and safe credit downgrade guards."""
from unittest.mock import patch

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations

from app.core.database import Base
from tests.test_assessment_management_migrations import migration


def test_learning_migration_matches_models_and_preserves_legacy_rows():
    engine = sa.create_engine("sqlite://")
    with engine.begin() as connection:
        for name in [
            "users",
            "skills",
            "exercises",
            "exercise_versions",
            "exercise_attempts",
            "spaced_review_items",
            "writing_task_versions",
        ]:
            connection.execute(sa.text(f"CREATE TABLE {name} (id CHAR(36) PRIMARY KEY)"))
        connection.execute(
            sa.text(
                "CREATE TABLE credit_grants (id CHAR(36) PRIMARY KEY, remaining_credits INTEGER NOT NULL)"
            )
        )
        connection.execute(sa.text("INSERT INTO users VALUES ('legacy-user')"))
        module = migration("0053_student_learning_journey.py")
        with (
            Operations.context(MigrationContext.configure(connection)),
            patch.object(module.context, "is_offline_mode", return_value=False),
        ):
            module.upgrade()
            # Compare the frozen revision with today's models, accounting for
            # exactly the columns added by 0060, 0061, 0063 and 0078.
            later_columns = {
                "learning_usage": {"referral_redemption_id", "referral_scope", "assessment_terms"},
                "learning_referrals": {"invitee_reward_grant_id"},
                "learning_practice_sessions": {"mode"},
                "learning_practice_items": {"is_review"},
            }
            names = [
                name
                for name in Base.metadata.tables
                if name.startswith(("study_", "learning_", "auth_refresh_"))
            ]
            for name in names:
                if name not in {
                    "study_plans",
                    "study_tasks",
                    "learning_practice_sessions",
                    "learning_practice_items",
                    "learning_review_outcomes",
                    "learning_completions",
                    "learning_feedback_jobs",
                    "learning_weekly_reminders",
                    "learning_usage",
                    "learning_referral_codes",
                    "learning_referrals",
                    "auth_refresh_sessions",
                }:
                    continue
                actual = {c["name"] for c in sa.inspect(connection).get_columns(name)}
                added = later_columns.get(name, set())
                assert actual.isdisjoint(added)
                assert actual | added == set(Base.metadata.tables[name].columns.keys())
            connection.execute(
                sa.text("INSERT INTO credit_grants VALUES (:id,:amount,:features)"),
                {"id": "restricted", "amount": 5, "features": json.dumps(["ai_writing"])},
            )
            with pytest.raises(RuntimeError, match="restricted credits"):
                module.downgrade()
            connection.execute(sa.text("UPDATE credit_grants SET remaining_credits=0"))
            module.downgrade()
        assert connection.execute(sa.text("SELECT id FROM users")).scalar() == "legacy-user"
        assert connection.execute(sa.text("SELECT COUNT(*) FROM credit_grants")).scalar() == 1


def test_assessment_usage_expansion_preserves_active_legacy_holds():
    engine = sa.create_engine("sqlite://")
    with engine.begin() as db, Operations.context(MigrationContext.configure(db)):
        db.exec_driver_sql(
            "CREATE TABLE learning_usage (id INTEGER PRIMARY KEY, status TEXT, units INTEGER)"
        )
        db.exec_driver_sql("INSERT INTO learning_usage VALUES (1,'reserved',1)")
        module = migration("0078_assessment_usage.py")
        for _ in range(2):
            module.upgrade()
            assert db.exec_driver_sql("SELECT * FROM learning_usage").one() == (
                1,
                "reserved",
                1,
                None,
            )
            module.downgrade()
            assert db.exec_driver_sql("SELECT * FROM learning_usage").one() == (1, "reserved", 1)
