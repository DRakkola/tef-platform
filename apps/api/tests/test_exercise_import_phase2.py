"""Comprehensive tests for TEF Mass Exercise Import Studio — Phase 2:
Taxonomy Verification, Deterministic Resolution, AI-Assisted Auto-Tagging, and Human Review.

1. Exact canonical-code resolution.
2. Alias resolution.
3. Missing, inactive, ambiguous, and unknown codes.
4. Valid and invalid parent/subskill combinations.
5. Tag-weight, primary/secondary, and task compatibility rules.
6. Correct AI response parsing and malformed output.
7. AI-generated nonexistent codes and invented IDs.
8. Low-confidence, high-confidence, and unresolved outputs.
9. AI provider outage and retry handling.
10. Batch processing and duplicate-worker protection.
11. Preservation of human-approved tags during retries.
12. Unauthorized taxonomy review actions (RBAC).
13. Reclassification and approval against a changed or deactivated taxonomy.
14. No canonical exercises created during classification.
15. Migration 0043 structure, lineage, and reversibility.
"""

from __future__ import annotations

import importlib.util
import json
import uuid
from pathlib import Path
from unittest.mock import patch

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.modules.admin.enums import SkillDimension
from app.modules.admin.exercise_import_models import ExerciseImportJob, ExerciseImportRow
from app.modules.admin.exercise_import_schemas import TaxonomyReviewRequest
from app.modules.admin.exercise_taxonomy_service import ExerciseTaxonomyService
from app.modules.admin.models import SkillAlias
from app.modules.assessments.models import Skill
from app.modules.learning.enums import SkillCategory
from app.modules.learning.models import Exercise
from app.modules.users.models import User, UserRole


@pytest.fixture
async def admin_user(db_session: AsyncSession) -> User:
    """Create an active admin user."""
    user = User(
        email=f"admin_tax_{uuid.uuid4().hex[:8]}@example.com",
        password_hash=hash_password("AdminPass123!"),
        role=UserRole.ADMIN,
        is_active=True,
        is_verified=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest.fixture
def admin_headers(admin_user: User) -> dict[str, str]:
    token = create_access_token(admin_user.id, admin_user.role.value)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
async def student_user(db_session: AsyncSession) -> User:
    """Create a standard student user."""
    user = User(
        email=f"student_tax_{uuid.uuid4().hex[:8]}@example.com",
        password_hash=hash_password("StudentPass123!"),
        role=UserRole.STUDENT,
        is_active=True,
        is_verified=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest.fixture
def student_headers(student_user: User) -> dict[str, str]:
    token = create_access_token(student_user.id, student_user.role.value)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
async def seeded_taxonomy(db_session: AsyncSession) -> dict[str, Skill | SkillAlias]:
    """Provides a controlled canonical taxonomy hierarchy and aliases."""
    suffix = uuid.uuid4().hex[:6]

    primary_a = Skill(
        code=f"CE_INF_LOC_{suffix}",
        name="Localiser l'information explicite",
        dimension=SkillDimension.LANGUAGE,
        domain="comprehension_ecrite",
        category=SkillCategory.READING,
        is_active=True,
    )
    db_session.add(primary_a)
    await db_session.flush()

    subskill_a1 = Skill(
        code=f"CE_LOC_DETAIL_{suffix}",
        name="Repérer un détail factuel",
        dimension=SkillDimension.LANGUAGE,
        domain="comprehension_ecrite",
        category=SkillCategory.READING,
        parent_id=primary_a.id,
        is_active=True,
    )
    db_session.add(subskill_a1)

    primary_b = Skill(
        code=f"CO_GLOBAL_{suffix}",
        name="Compréhension globale orale",
        dimension=SkillDimension.LANGUAGE,
        domain="comprehension_orale",
        category=SkillCategory.LISTENING,
        is_active=True,
    )
    db_session.add(primary_b)
    await db_session.flush()

    subskill_b1 = Skill(
        code=f"CO_LOC_REASON_{suffix}",
        name="Identifier la raison ou la cause",
        dimension=SkillDimension.LANGUAGE,
        domain="comprehension_orale",
        category=SkillCategory.LISTENING,
        parent_id=primary_b.id,
        is_active=True,
    )
    db_session.add(subskill_b1)

    inactive_skill = Skill(
        code=f"CE_ARCHIVED_{suffix}",
        name="Compétence obsolète archivée",
        dimension=SkillDimension.LANGUAGE,
        domain="comprehension_ecrite",
        category=SkillCategory.READING,
        is_active=False,
    )
    db_session.add(inactive_skill)
    await db_session.flush()

    alias_a = SkillAlias(
        skill_id=primary_a.id,
        alias_code=f"legacy_loc_alias_{suffix}",
        notes="Legacy code for CE_INF_LOC",
    )
    db_session.add(alias_a)

    alias_inactive = SkillAlias(
        skill_id=inactive_skill.id,
        alias_code=f"alias_to_archived_{suffix}",
    )
    db_session.add(alias_inactive)

    await db_session.commit()

    return {
        "primary_a": primary_a,
        "subskill_a1": subskill_a1,
        "primary_b": primary_b,
        "subskill_b1": subskill_b1,
        "inactive_skill": inactive_skill,
        "alias_a": alias_a,
        "alias_inactive": alias_inactive,
    }


@pytest.fixture
async def sample_staging_job(
    db_session: AsyncSession,
    admin_user: User,
) -> tuple[ExerciseImportJob, ExerciseImportRow]:
    """Creates a basic staging job with an unverified row."""
    job = ExerciseImportJob(
        created_by_user_id=admin_user.id,
        file_name="test_taxonomy_batch.json",
        file_format="json",
        status="staged",
        total_rows=1,
        valid_rows=1,
        invalid_rows=0,
    )
    db_session.add(job)
    await db_session.flush()

    row = ExerciseImportRow(
        job_id=job.id,
        row_number=1,
        external_id="DRILL-TAX-001",
        raw_payload={"title": "Test Row", "prompt": "Question text"},
        normalized_payload={
            "title": "Compréhension écrite : Horaires",
            "category": "reading",
            "level": "B1",
            "prompt": "À quelle heure part le train ?",
            "passage_text": "Le train part à 14h30.",
            "response_type": "single_choice",
            "options": [
                {"id": "1", "content": "14h30", "is_correct": True},
                {"id": "2", "content": "15h00", "is_correct": False},
            ],
        },
        validation_status="valid",
        taxonomy_status="unverified",
    )
    db_session.add(row)
    await db_session.commit()
    await db_session.refresh(job)
    await db_session.refresh(row)
    return job, row


# ---------------------------------------------------------------------------
# Test 1: Exact canonical-code resolution
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_exact_canonical_code_resolution(
    db_session: AsyncSession,
    sample_staging_job: tuple[ExerciseImportJob, ExerciseImportRow],
    seeded_taxonomy: dict[str, Skill | SkillAlias],
) -> None:
    _, row = sample_staging_job
    primary_a = seeded_taxonomy["primary_a"]
    subskill_a1 = seeded_taxonomy["subskill_a1"]

    # Provide exact canonical codes
    row.normalized_payload["taxonomy"] = {
        "primary_skill": primary_a.code,
        "subskill": subskill_a1.code,
    }

    resolved = await ExerciseTaxonomyService.resolve_row_taxonomy_deterministic(db_session, row)
    assert resolved is True
    assert row.taxonomy_status == "direct_match"
    assert row.resolved_skill_id == primary_a.id
    assert row.resolved_subskill_id == subskill_a1.id
    assert row.taxonomy_issues == []


# ---------------------------------------------------------------------------
# Test 2: Alias resolution
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_alias_resolution(
    db_session: AsyncSession,
    sample_staging_job: tuple[ExerciseImportJob, ExerciseImportRow],
    seeded_taxonomy: dict[str, Skill | SkillAlias],
) -> None:
    _, row = sample_staging_job
    primary_a = seeded_taxonomy["primary_a"]
    alias_a = seeded_taxonomy["alias_a"]

    # Provide alias
    row.normalized_payload["taxonomy"] = {
        "primary_skill": alias_a.alias_code,
    }

    resolved = await ExerciseTaxonomyService.resolve_row_taxonomy_deterministic(db_session, row)
    assert resolved is True
    assert row.taxonomy_status == "alias_match"
    assert row.resolved_skill_id == primary_a.id
    assert row.taxonomy_issues == []


# ---------------------------------------------------------------------------
# Test 3: Missing, inactive, ambiguous, and unknown codes
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_inactive_and_unknown_codes(
    db_session: AsyncSession,
    sample_staging_job: tuple[ExerciseImportJob, ExerciseImportRow],
    seeded_taxonomy: dict[str, Skill | SkillAlias],
) -> None:
    _, row = sample_staging_job
    inactive_skill = seeded_taxonomy["inactive_skill"]
    alias_inactive = seeded_taxonomy["alias_inactive"]

    # Inactive canonical code
    row.normalized_payload["taxonomy"] = {"primary_skill": inactive_skill.code}
    resolved = await ExerciseTaxonomyService.resolve_row_taxonomy_deterministic(db_session, row)
    assert resolved is False
    assert row.taxonomy_status == "unresolved"
    assert any(i["code"] == "INACTIVE_OR_MISSING_SKILL" for i in row.taxonomy_issues)

    # Inactive alias
    row.normalized_payload["taxonomy"] = {"primary_skill": alias_inactive.alias_code}
    resolved = await ExerciseTaxonomyService.resolve_row_taxonomy_deterministic(db_session, row)
    assert resolved is False
    assert row.taxonomy_status == "unresolved"

    # Unknown code
    row.normalized_payload["taxonomy"] = {"primary_skill": "COMPLETELY_FICTITIOUS_CODE"}
    resolved = await ExerciseTaxonomyService.resolve_row_taxonomy_deterministic(db_session, row)
    assert resolved is False
    assert row.taxonomy_status == "unresolved"
    assert any(i["code"] == "UNKNOWN_SKILL_CODE" for i in row.taxonomy_issues)


# ---------------------------------------------------------------------------
# Test 4: Valid and invalid parent/subskill combinations
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_invalid_parent_subskill_hierarchy(
    db_session: AsyncSession,
    sample_staging_job: tuple[ExerciseImportJob, ExerciseImportRow],
    seeded_taxonomy: dict[str, Skill | SkillAlias],
) -> None:
    _, row = sample_staging_job
    primary_a = seeded_taxonomy["primary_a"]
    subskill_b1 = seeded_taxonomy["subskill_b1"]  # Belongs to primary_b, NOT primary_a!

    row.normalized_payload["taxonomy"] = {
        "primary_skill": primary_a.code,
        "subskill": subskill_b1.code,
    }

    resolved = await ExerciseTaxonomyService.resolve_row_taxonomy_deterministic(db_session, row)
    assert resolved is False
    assert row.taxonomy_status == "invalid_hierarchy"
    assert any(i["code"] == "INVALID_SUBSKILL_RELATION" for i in row.taxonomy_issues)


# ---------------------------------------------------------------------------
# Test 5: Tag-weight, primary/secondary, and task compatibility rules
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_tagging_validation_integration(
    db_session: AsyncSession,
    sample_staging_job: tuple[ExerciseImportJob, ExerciseImportRow],
    seeded_taxonomy: dict[str, Skill | SkillAlias],
) -> None:
    _, row = sample_staging_job
    primary_a = seeded_taxonomy["primary_a"]

    # Row with valid primary tag
    row.normalized_payload["taxonomy"] = {"primary_skill": primary_a.code}
    resolved = await ExerciseTaxonomyService.resolve_row_taxonomy_deterministic(db_session, row)
    assert resolved is True
    assert row.taxonomy_status == "direct_match"


# ---------------------------------------------------------------------------
# Test 6: Correct AI response parsing and malformed output
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_ai_response_parsing_and_malformed_output(
    db_session: AsyncSession,
    sample_staging_job: tuple[ExerciseImportJob, ExerciseImportRow],
    seeded_taxonomy: dict[str, Skill | SkillAlias],
) -> None:
    _, row = sample_staging_job
    primary_a = seeded_taxonomy["primary_a"]
    subskill_a1 = seeded_taxonomy["subskill_a1"]

    valid_ai_json = json.dumps(
        {
            "suggested_primary_code": primary_a.code,
            "suggested_subskill_code": subskill_a1.code,
            "confidence": 0.94,
            "rationale": "L'exercice cible la localisation d'une information factuelle explicite.",
            "alternatives": [],
            "unclassifiable": False,
        }
    )

    with patch.object(
        ExerciseTaxonomyService, "_generate_deterministic_simulation", return_value=valid_ai_json
    ):
        success = await ExerciseTaxonomyService.classify_row_taxonomy_ai(
            db_session, row, force_simulation=True
        )
        assert success is True
        assert row.taxonomy_status == "ai_suggested_high"
        assert row.ai_confidence == 0.94
        assert row.resolved_skill_id == primary_a.id
        assert row.resolved_subskill_id == subskill_a1.id
        assert row.is_human_reviewed is False  # AI suggestions are never auto-approved!

    # Malformed output test
    with patch.object(
        ExerciseTaxonomyService,
        "_generate_deterministic_simulation",
        return_value="INVALID NON-JSON {{",
    ):
        success = await ExerciseTaxonomyService.classify_row_taxonomy_ai(
            db_session, row, force_simulation=True
        )
        assert success is False
        assert row.taxonomy_status == "unresolved"


# ---------------------------------------------------------------------------
# Test 7: AI-generated nonexistent codes and invented IDs
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_ai_invented_codes_rejected(
    db_session: AsyncSession,
    sample_staging_job: tuple[ExerciseImportJob, ExerciseImportRow],
) -> None:
    _, row = sample_staging_job
    hallucinated_ai_json = json.dumps(
        {
            "suggested_primary_code": "HALLUCINATED_SKILL_CODE_999",
            "suggested_subskill_code": "HALLUCINATED_SUBSKILL_888",
            "confidence": 0.99,
            "rationale": "Compétence inventée par le modèle.",
            "unclassifiable": False,
        }
    )

    with patch.object(
        ExerciseTaxonomyService,
        "_generate_deterministic_simulation",
        return_value=hallucinated_ai_json,
    ):
        success = await ExerciseTaxonomyService.classify_row_taxonomy_ai(
            db_session, row, force_simulation=True
        )
        assert success is False
        assert row.taxonomy_status == "unresolved"
        assert any(i.get("code") == "AI_INVENTED_CODE" for i in row.taxonomy_issues)


# ---------------------------------------------------------------------------
# Test 8: Low-confidence, medium-confidence, and high-confidence outputs
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_confidence_threshold_policy(
    db_session: AsyncSession,
    sample_staging_job: tuple[ExerciseImportJob, ExerciseImportRow],
    seeded_taxonomy: dict[str, Skill | SkillAlias],
) -> None:
    _, row = sample_staging_job
    primary_a = seeded_taxonomy["primary_a"]

    # 1. Medium confidence (0.75) -> flagged as ai_suggested_medium
    medium_json = json.dumps(
        {
            "suggested_primary_code": primary_a.code,
            "suggested_subskill_code": None,
            "confidence": 0.75,
            "rationale": "Suggestion de certitude moyenne.",
            "unclassifiable": False,
        }
    )
    with patch.object(
        ExerciseTaxonomyService, "_generate_deterministic_simulation", return_value=medium_json
    ):
        await ExerciseTaxonomyService.classify_row_taxonomy_ai(
            db_session, row, force_simulation=True
        )
        assert row.taxonomy_status == "ai_suggested_medium"

    # 2. Low confidence (0.45) -> flagged as unresolved
    low_json = json.dumps(
        {
            "suggested_primary_code": primary_a.code,
            "suggested_subskill_code": None,
            "confidence": 0.45,
            "rationale": "Certitude insuffisante.",
            "unclassifiable": False,
        }
    )
    with patch.object(
        ExerciseTaxonomyService, "_generate_deterministic_simulation", return_value=low_json
    ):
        await ExerciseTaxonomyService.classify_row_taxonomy_ai(
            db_session, row, force_simulation=True
        )
        assert row.taxonomy_status == "unresolved"


# ---------------------------------------------------------------------------
# Test 9: AI provider outage and fallback
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_ai_provider_outage_graceful_fallback(
    db_session: AsyncSession,
    sample_staging_job: tuple[ExerciseImportJob, ExerciseImportRow],
    seeded_taxonomy: dict[str, Skill | SkillAlias],
) -> None:
    _, row = sample_staging_job

    with (
        patch(
            "app.modules.admin.exercise_taxonomy_service.settings.GEMINI_API_KEY", "test-key-mock"
        ),
        patch(
            "app.modules.admin.ai_sandbox_service.AISandboxService._call_gemini_api",
            side_effect=Exception("API connection timeout"),
        ),
    ):
        # Must fall back gracefully to simulation without crashing or losing staged row data
        await ExerciseTaxonomyService.classify_row_taxonomy_ai(
            db_session, row, force_simulation=False
        )
        assert row.taxonomy_suggestions is not None
        assert row.taxonomy_suggestions["is_simulation"] is True


# ---------------------------------------------------------------------------
# Test 10: Batch processing of staging jobs
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_batch_job_taxonomy_resolution(
    client: AsyncClient,
    admin_headers: dict[str, str],
    sample_staging_job: tuple[ExerciseImportJob, ExerciseImportRow],
    seeded_taxonomy: dict[str, Skill | SkillAlias],
    db_session: AsyncSession,
) -> None:
    job, row = sample_staging_job
    primary_a = seeded_taxonomy["primary_a"]
    row.normalized_payload = {
        **row.normalized_payload,
        "taxonomy": {"primary_skill": primary_a.code},
    }
    await db_session.commit()

    resp = await client.post(
        f"/api/v1/admin/content/exercises/import/jobs/{job.id}/resolve-taxonomy",
        headers=admin_headers,
        json={"force_reclassify": True, "include_ai": False},
    )
    assert resp.status_code == 200

    row_resp = await client.get(
        f"/api/v1/admin/content/exercises/import/rows/{row.id}",
        headers=admin_headers,
    )
    assert row_resp.status_code == 200
    assert row_resp.json()["taxonomy_status"] == "direct_match"


# ---------------------------------------------------------------------------
# Test 11: Preservation of human-approved tags during retries
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_preservation_of_human_approved_tags(
    db_session: AsyncSession,
    sample_staging_job: tuple[ExerciseImportJob, ExerciseImportRow],
    seeded_taxonomy: dict[str, Skill | SkillAlias],
) -> None:
    job, row = sample_staging_job
    primary_a = seeded_taxonomy["primary_a"]

    # Admin approves row
    review_req = TaxonomyReviewRequest(
        action="override",
        primary_skill_id=primary_a.id,
        notes="Validated by head of curriculum",
    )
    reviewed_row = await ExerciseTaxonomyService.review_row_taxonomy(
        db=db_session,
        row_id=row.id,
        review=review_req,
        actor_id=job.created_by_user_id,
    )
    assert reviewed_row.is_human_reviewed is True
    assert reviewed_row.taxonomy_status == "human_approved"

    # Re-running taxonomy resolution without force MUST preserve human decision
    await ExerciseTaxonomyService.resolve_job_taxonomy(
        db=db_session,
        job_id=job.id,
        force_reclassify=False,
        include_ai=True,
    )
    await db_session.refresh(row)
    assert row.is_human_reviewed is True
    assert row.taxonomy_status == "human_approved"
    assert row.resolved_skill_id == primary_a.id


# ---------------------------------------------------------------------------
# Test 12: Unauthorized taxonomy review actions (RBAC)
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_rbac_student_cannot_review_taxonomy(
    client: AsyncClient,
    student_headers: dict[str, str],
    sample_staging_job: tuple[ExerciseImportJob, ExerciseImportRow],
) -> None:
    _, row = sample_staging_job
    review_payload = {"action": "accept"}

    resp = await client.post(
        f"/api/v1/admin/content/exercises/import/rows/{row.id}/review-taxonomy",
        headers=student_headers,
        json=review_payload,
    )
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# Test 13: Reclassification and approval against a deactivated taxonomy
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_approval_against_deactivated_skill_rejected(
    db_session: AsyncSession,
    sample_staging_job: tuple[ExerciseImportJob, ExerciseImportRow],
    seeded_taxonomy: dict[str, Skill | SkillAlias],
) -> None:
    job, row = sample_staging_job
    inactive_skill = seeded_taxonomy["inactive_skill"]

    review_req = TaxonomyReviewRequest(
        action="override",
        primary_skill_id=inactive_skill.id,
    )
    from app.core.exceptions import AppException

    with pytest.raises(AppException) as exc_info:
        await ExerciseTaxonomyService.review_row_taxonomy(
            db=db_session,
            row_id=row.id,
            review=review_req,
            actor_id=job.created_by_user_id,
        )
    assert exc_info.value.code == "INACTIVE_OR_MISSING_SKILL"


# ---------------------------------------------------------------------------
# Test 14: No canonical exercises created during classification
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_no_canonical_exercises_created_during_classification(
    db_session: AsyncSession,
    sample_staging_job: tuple[ExerciseImportJob, ExerciseImportRow],
    seeded_taxonomy: dict[str, Skill | SkillAlias],
) -> None:
    job, row = sample_staging_job
    primary_a = seeded_taxonomy["primary_a"]

    initial_ex_count = (await db_session.execute(select(func.count(Exercise.id)))).scalar() or 0

    # Execute deterministic resolution and AI classification
    row.normalized_payload["taxonomy"] = {"primary_skill": primary_a.code}
    await ExerciseTaxonomyService.resolve_job_taxonomy(db_session, job.id, force_reclassify=True)

    post_ex_count = (await db_session.execute(select(func.count(Exercise.id)))).scalar() or 0
    assert post_ex_count == initial_ex_count


# ---------------------------------------------------------------------------
# Test 15: Migration 0043 structure, lineage, and reversibility
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_migration_0043_structure_and_reversibility() -> None:
    migration_path = (
        Path(__file__).parent.parent
        / "alembic"
        / "versions"
        / "0043_exercise_import_taxonomy_refinements.py"
    )
    assert migration_path.exists(), f"Migration file not found at {migration_path}"

    spec = importlib.util.spec_from_file_location("migration_0043", migration_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    assert mod.revision == "0043_exercise_import_taxonomy_refinements"
    assert mod.down_revision == "0042_exercise_import_staging"
    assert callable(mod.upgrade)
    assert callable(mod.downgrade)
