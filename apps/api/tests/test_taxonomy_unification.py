"""Tests for unified taxonomy across skills, exercises, and drills.

Verifies that SkillDomain is the canonical domain grouping, that Exercise and
ExerciseVersion store and synchronize both domain and category, and that
import staging, public endpoints, and admin APIs seamlessly handle both.
"""

from __future__ import annotations

import datetime
import uuid
import pytest
from pydantic import ValidationError

from app.modules.admin.exercise_import_schemas import (
    ExerciseImportItemSchema,
    ExerciseImportOptionSchema,
)
from app.modules.admin.exercise_import_service import ExerciseImportService
from app.modules.admin.models import ExerciseVersion
from app.modules.admin.schemas import (
    AdminExerciseCreate,
    AdminExerciseResponse,
    AdminExerciseUpdate,
)
from app.modules.admin.enums import ContentStatus
from app.modules.learning.enums import SkillCategory, SkillDomain
from app.modules.learning.models import Exercise
from app.modules.learning.schemas import ExerciseResponse


class TestTaxonomyUnificationEnumsAndModels:
    def test_skill_domain_and_category_alias(self):
        """SkillDomain must define canonical domains and SkillCategory must alias it."""
        assert SkillCategory is SkillDomain
        assert SkillDomain.READING.value == "reading"
        assert SkillDomain.LISTENING.value == "listening"
        assert SkillDomain.WRITING.value == "writing"
        assert SkillDomain.SPEAKING.value == "speaking"
        assert SkillDomain.VOCABULARY.value == "vocabulary"
        assert SkillDomain.GRAMMAR.value == "grammar"
        assert SkillDomain.CONJUGATION.value == "conjugation"

    def test_exercise_model_constructor_sync_domain_to_category(self):
        """Supplying domain in Exercise constructor populates category."""
        ex = Exercise(
            title="Grammar drill",
            prompt="Choose the correct tense",
            domain="grammar",
            level="B2",
            difficulty=3,
        )
        assert ex.domain == "grammar"
        assert ex.category == "grammar"

    def test_exercise_model_constructor_sync_category_to_domain(self):
        """Supplying category in Exercise constructor populates domain."""
        ex = Exercise(
            title="Reading drill",
            prompt="Read and answer",
            category=SkillCategory.READING,
            level="B1",
            difficulty=2,
        )
        assert ex.domain == "reading"
        assert ex.category == SkillCategory.READING

    def test_exercise_version_constructor_sync(self):
        """ExerciseVersion syncs domain and category."""
        ev1 = ExerciseVersion(
            exercise_id=uuid.uuid4(),
            version=1,
            title="Version 1",
            prompt="Prompt",
            domain="vocabulary",
            level="A2",
            difficulty=1,
            points=1,
            options_payload=[],
        )
        assert ev1.domain == "vocabulary"
        assert ev1.category == "vocabulary"

        ev2 = ExerciseVersion(
            exercise_id=uuid.uuid4(),
            version=1,
            title="Version 2",
            prompt="Prompt",
            category="conjugation",
            level="B1",
            difficulty=2,
            points=2,
            options_payload=[],
        )
        assert ev2.domain == "conjugation"
        assert ev2.category == "conjugation"


class TestAdminExerciseSchemasHarmonization:
    def test_admin_exercise_create_with_domain(self):
        """AdminExerciseCreate with domain automatically harmonizes category."""
        create_payload = AdminExerciseCreate(
            title="Test domain create",
            prompt="Prompt here",
            domain=SkillDomain.CONJUGATION,
            level="B2",
            difficulty=3,
            points=5,
            options_payload=[
                {"content": "A", "is_correct": True},
                {"content": "B", "is_correct": False},
            ],
        )
        assert create_payload.domain == SkillDomain.CONJUGATION
        assert create_payload.category == SkillDomain.CONJUGATION

    def test_admin_exercise_create_with_category(self):
        """AdminExerciseCreate with category automatically harmonizes domain."""
        create_payload = AdminExerciseCreate(
            title="Test category create",
            prompt="Prompt here",
            category=SkillCategory.VOCABULARY,
            level="A1",
            difficulty=1,
            points=2,
            options_payload=[
                {"content": "A", "is_correct": True},
                {"content": "B", "is_correct": False},
            ],
        )
        assert create_payload.domain == SkillDomain.VOCABULARY
        assert create_payload.category == SkillDomain.VOCABULARY

    def test_admin_exercise_update_with_domain(self):
        """AdminExerciseUpdate harmonizes domain and category."""
        update_payload = AdminExerciseUpdate(domain=SkillDomain.READING)
        assert update_payload.domain == SkillDomain.READING
        assert update_payload.category == SkillDomain.READING

        update_payload2 = AdminExerciseUpdate(category=SkillCategory.LISTENING)
        assert update_payload2.domain == SkillDomain.LISTENING
        assert update_payload2.category == SkillDomain.LISTENING


class TestExerciseImportHarmonization:
    def test_import_item_schema_with_domain(self):
        """ExerciseImportItemSchema accepts domain and validates against SkillDomain."""
        payload = {
            "title": "Passé composé exercise",
            "domain": "conjugation",
            "level": "B1",
            "difficulty": 2,
            "prompt": "Choisissez le bon auxiliaire.",
            "options": [
                {"id": "opt-1", "content": "suis allé", "is_correct": True},
                {"id": "opt-2", "content": "ai allé", "is_correct": False},
            ],
        }
        item = ExerciseImportItemSchema.model_validate(payload)
        assert item.domain == "conjugation"
        assert item.category == "conjugation"

    def test_import_item_schema_with_category(self):
        """ExerciseImportItemSchema accepts category and validates against SkillDomain."""
        payload = {
            "title": "Synonym exercise",
            "category": "vocabulary",
            "level": "B2",
            "difficulty": 3,
            "prompt": "Quel est le synonyme de rapide ?",
            "options": [
                {"id": "opt-1", "content": "véloce", "is_correct": True},
                {"id": "opt-2", "content": "lent", "is_correct": False},
            ],
        }
        item = ExerciseImportItemSchema.model_validate(payload)
        assert item.domain == "vocabulary"
        assert item.category == "vocabulary"

    def test_import_item_schema_invalid_domain_raises(self):
        """ExerciseImportItemSchema rejects invalid domain/category values."""
        payload = {
            "title": "Invalid exercise",
            "domain": "astronomy",
            "level": "B2",
            "prompt": "Question ?",
            "options": [
                {"id": "1", "content": "A", "is_correct": True},
                {"id": "2", "content": "B", "is_correct": False},
            ],
        }
        with pytest.raises(ValidationError) as exc_info:
            ExerciseImportItemSchema.model_validate(payload)
        assert "Domaine ou catégorie invalide" in str(exc_info.value)

    def test_csv_parser_reads_domain_column(self):
        """ExerciseImportService._parse_csv_row reads domain column."""
        row_dict = {
            "title": "CSV domain exercise",
            "domain": "speaking",
            "level": "C1",
            "prompt": "Répétez la phrase.",
            "difficulty": "4",
            "points": "5",
            "options": '[{"id": "1", "content": "A", "is_correct": true}, {"id": "2", "content": "B", "is_correct": false}]',
        }
        candidate, errors = ExerciseImportService._parse_csv_row(row_dict)
        assert not errors
        assert candidate["domain"] == "speaking"
        assert candidate["category"] == "speaking"


class TestResponseSerialization:
    def test_exercise_response_contains_both_domain_and_category(self):
        """ExerciseResponse serializes both domain and category."""
        raw_dict = {
            "id": uuid.uuid4(),
            "title": "Practice Drill",
            "instructions": "Follow prompt",
            "domain": "reading",
            "category": "reading",
            "level": "B2",
            "difficulty": 3,
            "question_type": "single_choice",
            "response_type": "single_choice",
            "prompt": "Read the text",
            "points": 5,
            "options": [{"content": "Option A", "order_index": 0}],
            "skills": ["Reading Comprehension"],
        }
        resp = ExerciseResponse.model_validate(raw_dict)
        assert resp.domain == SkillDomain.READING
        assert resp.category == SkillCategory.READING


class TestDatabaseAndServiceTaxonomyIntegration:
    @pytest.mark.asyncio
    async def test_admin_service_create_and_filter_by_domain(self, db_session: AsyncSession):
        """AdminContentService creates exercise with domain and filters by domain or category."""
        from app.modules.admin.service import AdminContentService
        from app.modules.learning.service import LearningService

        create_payload = AdminExerciseCreate(
            title=f"Taxonomy Test Exercise {uuid.uuid4().hex[:6]}",
            prompt="Sélectionnez la bonne forme.",
            domain=SkillDomain.GRAMMAR,
            level="B2",
            difficulty=3,
            points=5,
            options_payload=[
                {"content": "A", "is_correct": True},
                {"content": "B", "is_correct": False},
            ],
            status=ContentStatus.PUBLISHED,
        )
        ex = await AdminContentService.create_exercise(db=db_session, payload=create_payload)
        await db_session.commit()
        await db_session.refresh(ex)

        assert ex.domain == "grammar"
        assert ex.category.value if hasattr(ex.category, "value") else ex.category == "grammar"

        # 1. Filter by domain
        items_by_dom, total_dom = await AdminContentService.list_exercises(
            db=db_session,
            domain="grammar",
            page=1,
            page_size=100,
        )
        assert any(item.id == ex.id for item in items_by_dom)

        # 2. Filter by legacy category
        items_by_cat, total_cat = await AdminContentService.list_exercises(
            db=db_session,
            category="grammar",
            page=1,
            page_size=100,
        )
        assert any(item.id == ex.id for item in items_by_cat)

        # 3. LearningService practice listing returns domain
        practice_items = await LearningService.list_exercises(
            db=db_session,
            domain=SkillDomain.GRAMMAR,
        )
        matching = next((p for p in practice_items if p["id"] == ex.id), None)
        assert matching is not None
        assert matching["domain"] == "grammar"
        assert matching["category"] == "grammar" or matching["category"] == SkillCategory.GRAMMAR

    def test_migration_0045_lineage_and_structure(self):
        """Migration 0045 must cleanly connect to 0044 and define upgrade/downgrade."""
        import importlib.util
        from pathlib import Path

        migration_path = (
            Path(__file__).parent.parent
            / "alembic"
            / "versions"
            / "0045_unify_exercise_domain_taxonomy.py"
        )
        assert migration_path.exists(), f"Migration file missing: {migration_path}"

        spec = importlib.util.spec_from_file_location("migration_0045", migration_path)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        assert mod.revision == "0045_unify_exercise_domain_taxonomy"
        assert mod.down_revision == "0044_exercise_import_commit_duplicates"
        assert callable(getattr(mod, "upgrade", None))
        assert callable(getattr(mod, "downgrade", None))
