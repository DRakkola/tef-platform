"""Tests for Gemini Question Batch Generation and Prompt Engineering (tef.exercise.import.v1)."""

import uuid
from unittest.mock import patch

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppException
from app.core.security import create_access_token, hash_password
from app.modules.admin.ai_exercise_schemas import AIBatchQuestionGenerationRequest
from app.modules.admin.ai_exercise_service import AIExerciseGenerationService
from app.modules.admin.exercise_import_models import ExerciseImportJob, ExerciseImportRow
from app.modules.admin.exercise_import_schemas import ExerciseImportFilePayload
from app.modules.assessments.models import Skill
from app.modules.learning.enums import SkillCategory
from app.modules.users.models import User, UserRole


@pytest.fixture
async def admin_user(db_session: AsyncSession) -> User:
    """Create an active admin user."""
    user = User(
        email=f"admin_batch_{uuid.uuid4().hex[:8]}@example.com",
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
async def student_headers(db_session: AsyncSession) -> dict[str, str]:
    user = User(
        email=f"student_batch_{uuid.uuid4().hex[:8]}@example.com",
        password_hash=hash_password("StudentPass123!"),
        role=UserRole.STUDENT,
        is_active=True,
        is_verified=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    token = create_access_token(user.id, user.role.value)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
async def canonical_parent_skill(db_session: AsyncSession) -> Skill:
    """Create a canonical grammar parent skill with subskills."""
    parent = Skill(
        code=f"GRAM_SUBJ_{uuid.uuid4().hex[:6].upper()}",
        name="Subjonctif Présent et Connecteurs",
        category=SkillCategory.GRAMMAR,
        domain="general",
        is_active=True,
    )
    db_session.add(parent)
    await db_session.flush()

    sub1 = Skill(
        code=f"SUBJ_VOL_{uuid.uuid4().hex[:6].upper()}",
        name="Verbes de volonté et obligation",
        category=SkillCategory.GRAMMAR,
        parent_id=parent.id,
        is_active=True,
    )
    sub2 = Skill(
        code=f"SUBJ_SENT_{uuid.uuid4().hex[:6].upper()}",
        name="Verbes de sentiment et doute",
        category=SkillCategory.GRAMMAR,
        parent_id=parent.id,
        is_active=True,
    )
    db_session.add_all([sub1, sub2])
    await db_session.commit()
    await db_session.refresh(parent)
    return parent


@pytest.fixture
async def reading_skill(db_session: AsyncSession) -> Skill:
    """Create a canonical reading skill without subskills."""
    skill = Skill(
        code=f"CE_VOC_{uuid.uuid4().hex[:6].upper()}",
        name="Compréhension écrite : Vocabulaire contextualisé",
        category=SkillCategory.READING,
        domain="general",
        is_active=True,
    )
    db_session.add(skill)
    await db_session.commit()
    await db_session.refresh(skill)
    return skill


# ---------------------------------------------------------------------------
# Test 1: Category Locking & Skill Compatibility
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_category_locking(
    canonical_parent_skill: Skill,
    reading_skill: Skill,
) -> None:
    # Grammar skill must lock to grammar
    locked_cat_grammar = AIExerciseGenerationService.resolve_locked_category(canonical_parent_skill)
    assert locked_cat_grammar == "grammar"

    # Reading skill must lock to reading
    locked_cat_reading = AIExerciseGenerationService.resolve_locked_category(reading_skill)
    assert locked_cat_reading == "reading"


# ---------------------------------------------------------------------------
# Test 2: Prompt Building with Single Skill (generate_for_subskills=False)
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_build_prompt_single_skill(
    db_session: AsyncSession,
    reading_skill: Skill,
) -> None:
    req = AIBatchQuestionGenerationRequest(
        skill_id=reading_skill.id,
        number_of_questions=4,
        cefr_min_level="A2",
        cefr_max_level="B1",
        generate_for_subskills=False,
    )

    (
        skill,
        subskills,
        locked_category,
        system_prompt,
        user_prompt,
    ) = await AIExerciseGenerationService.build_batch_question_prompt(db_session, req)

    assert skill.id == reading_skill.id
    assert subskills == []
    assert locked_category == "reading"
    assert "tef.exercise.import.v1" in system_prompt
    assert "COMPATIBILITÉ CATÉGORIE" in system_prompt
    assert f"Catégorie imposée (obligatoire) : {locked_category}" in user_prompt
    assert "Du niveau A2 au niveau B1" in user_prompt
    assert (
        "Concentre l'ensemble des 4 questions exclusivement sur la compétence principale"
        in user_prompt
    )


# ---------------------------------------------------------------------------
# Test 3: Prompt Building with Subskills Injection (generate_for_subskills=True)
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_build_prompt_with_subskills(
    db_session: AsyncSession,
    canonical_parent_skill: Skill,
) -> None:
    req = AIBatchQuestionGenerationRequest(
        skill_id=canonical_parent_skill.id,
        number_of_questions=6,
        cefr_min_level="B1",
        cefr_max_level="B2",
        generate_for_subskills=True,
    )

    (
        _skill,
        subskills,
        locked_category,
        _,
        user_prompt,
    ) = await AIExerciseGenerationService.build_batch_question_prompt(db_session, req)

    assert len(subskills) == 2
    assert locked_category == "grammar"
    assert (
        "Répartis équitablement les 6 questions sur les sous-compétences canoniques suivantes"
        in user_prompt
    )
    for sub in subskills:
        assert sub.code in user_prompt


# ---------------------------------------------------------------------------
# Test 4: CEFR Range Validation
# ---------------------------------------------------------------------------
def test_cefr_range_validation(reading_skill: Skill) -> None:
    with pytest.raises(ValueError, match="cannot be higher than cefr_max_level"):
        AIBatchQuestionGenerationRequest(
            skill_id=reading_skill.id,
            cefr_min_level="C1",
            cefr_max_level="A2",
        )


# ---------------------------------------------------------------------------
# Test 5: End-to-End Batch Generation with Deterministic Simulation
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_generate_batch_deterministic_simulation(
    client: AsyncClient,
    admin_headers: dict[str, str],
    canonical_parent_skill: Skill,
) -> None:
    resp = await client.post(
        "/api/v1/admin/content/exercises/generate-batch",
        headers=admin_headers,
        json={
            "skill_id": str(canonical_parent_skill.id),
            "number_of_questions": 5,
            "cefr_min_level": "B1",
            "cefr_max_level": "B2",
            "generate_for_subskills": True,
            "force_simulation": True,
            "auto_stage": False,
        },
    )
    assert resp.status_code == 200
    data = resp.json()

    assert data["total_generated"] == 5
    assert data["metadata"]["is_simulation"] is True

    payload = data["import_payload"]
    assert payload["schema_version"] == "tef.exercise.import.v1"
    assert len(payload["exercises"]) == 5

    # Strictly validate that the payload satisfies the import schema
    validated = ExerciseImportFilePayload.model_validate(payload)
    assert len(validated.exercises) == 5

    # Validate each exercise properties
    for ex in validated.exercises:
        assert ex.category == "grammar"  # Strict category locking!
        assert ex.response_type == "single_choice"
        assert ex.level in ["B1", "B2"]
        assert len(ex.options) >= 2
        correct_count = sum(1 for o in ex.options if o.is_correct)
        assert correct_count == 1
        for opt in ex.options:
            if not opt.is_correct:
                assert opt.distractor_rationale is not None


# ---------------------------------------------------------------------------
# Test 6: Auto-Staging into Mass Exercise Import Studio
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_generate_batch_auto_staging(
    client: AsyncClient,
    admin_headers: dict[str, str],
    reading_skill: Skill,
    db_session: AsyncSession,
) -> None:
    resp = await client.post(
        "/api/v1/admin/content/exercises/generate-batch",
        headers=admin_headers,
        json={
            "skill_id": str(reading_skill.id),
            "number_of_questions": 3,
            "cefr_min_level": "A2",
            "cefr_max_level": "A2",
            "generate_for_subskills": False,
            "force_simulation": True,
            "auto_stage": True,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["staged_job_id"] is not None

    staged_job_id = uuid.UUID(data["staged_job_id"])
    job = await db_session.get(ExerciseImportJob, staged_job_id)
    assert job is not None
    assert job.status == "staged"
    assert job.total_rows == 3
    assert job.valid_rows == 3
    assert job.invalid_rows == 0

    rows_result = await db_session.execute(
        select(ExerciseImportRow).where(ExerciseImportRow.job_id == staged_job_id)
    )
    rows = list(rows_result.scalars().all())
    assert len(rows) == 3
    for row in rows:
        assert row.validation_status == "valid"
        assert row.normalized_payload["category"] == "reading"


# ---------------------------------------------------------------------------
# Test 7: Inactive or Missing Skill Rejection
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_missing_skill_rejected(
    client: AsyncClient,
    admin_headers: dict[str, str],
) -> None:
    random_id = uuid.uuid4()
    resp = await client.post(
        "/api/v1/admin/content/exercises/generate-batch",
        headers=admin_headers,
        json={
            "skill_id": str(random_id),
            "number_of_questions": 3,
            "force_simulation": True,
        },
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "INACTIVE_OR_MISSING_SKILL"


# ---------------------------------------------------------------------------
# Test 8: RBAC Student Forbidden
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_student_forbidden(
    client: AsyncClient,
    student_headers: dict[str, str],
    reading_skill: Skill,
) -> None:
    resp = await client.post(
        "/api/v1/admin/content/exercises/generate-batch",
        headers=student_headers,
        json={
            "skill_id": str(reading_skill.id),
            "number_of_questions": 3,
            "force_simulation": True,
        },
    )
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# Test 9: Provider Call Failure Raises 502 (No Fallback to Simulation)
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_batch_generate_provider_failure_raises_502(
    client: AsyncClient,
    admin_headers: dict[str, str],
    reading_skill: Skill,
) -> None:
    with patch(
        "app.modules.admin.ai_sandbox_service.AISandboxService._call_gemini_api",
        side_effect=RuntimeError("Google Gemini API returned status 503"),
    ):
        resp = await client.post(
            "/api/v1/admin/content/exercises/generate-batch",
            headers=admin_headers,
            json={
                "skill_id": str(reading_skill.id),
                "number_of_questions": 3,
                "force_simulation": False,
            },
        )
        assert resp.status_code == 502
        data = resp.json()
        assert data["error"]["code"] == "AI_PROVIDER_CALL_FAILED"
        assert "503" in data["error"]["message"]


# ---------------------------------------------------------------------------
# Test 10: Provider Returns Invalid JSON Raises 502 (No Fallback to Simulation)
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_batch_generate_invalid_json_raises_502(
    client: AsyncClient,
    admin_headers: dict[str, str],
    reading_skill: Skill,
) -> None:
    with patch(
        "app.modules.admin.ai_sandbox_service.AISandboxService._call_gemini_api",
        return_value=("This is not JSON at all!", 10, 20),
    ):
        resp = await client.post(
            "/api/v1/admin/content/exercises/generate-batch",
            headers=admin_headers,
            json={
                "skill_id": str(reading_skill.id),
                "number_of_questions": 3,
                "force_simulation": False,
            },
        )
        assert resp.status_code == 502
        data = resp.json()
        assert data["error"]["code"] == "AI_INVALID_JSON_RESPONSE"


# ---------------------------------------------------------------------------
# Test 11: Provider Returns Malformed Payload Structure Raises 502
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_batch_generate_missing_exercises_array_raises_502(
    client: AsyncClient,
    admin_headers: dict[str, str],
    reading_skill: Skill,
) -> None:
    with patch(
        "app.modules.admin.ai_sandbox_service.AISandboxService._call_gemini_api",
        return_value=('{"schema_version": "tef.exercise.import.v1", "wrong_key": []}', 10, 20),
    ):
        resp = await client.post(
            "/api/v1/admin/content/exercises/generate-batch",
            headers=admin_headers,
            json={
                "skill_id": str(reading_skill.id),
                "number_of_questions": 3,
                "force_simulation": False,
            },
        )
        assert resp.status_code == 502
        data = resp.json()
        assert data["error"]["code"] == "AI_INVALID_PAYLOAD_STRUCTURE"


# ---------------------------------------------------------------------------
# Test 12: Schema Validation Failure Raises 502
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_batch_generate_schema_validation_failure_raises_502(
    client: AsyncClient,
    admin_headers: dict[str, str],
    reading_skill: Skill,
) -> None:
    # Exercise with invalid options (no text, wrong shape)
    invalid_payload = {
        "schema_version": "tef.exercise.import.v1",
        "exercises": [
            {
                "title": "T",
                "prompt": "P",
                "category": "reading",
                "response_type": "single_choice",
                "level": "B2",
                "options": [],  # Options must have at least 2
            }
        ],
    }
    with patch(
        "app.modules.admin.ai_sandbox_service.AISandboxService._call_gemini_api",
        return_value=(str(invalid_payload).replace("'", '"'), 10, 20),
    ):
        resp = await client.post(
            "/api/v1/admin/content/exercises/generate-batch",
            headers=admin_headers,
            json={
                "skill_id": str(reading_skill.id),
                "number_of_questions": 3,
                "force_simulation": False,
            },
        )
        assert resp.status_code == 502
        data = resp.json()
        assert data["error"]["code"] == "AI_SCHEMA_VALIDATION_FAILED"


# ---------------------------------------------------------------------------
# Test 13: Missing Gemini API Key Raises 500 when force_simulation=False
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_batch_generate_missing_api_key_raises_500(
    client: AsyncClient,
    admin_headers: dict[str, str],
    reading_skill: Skill,
) -> None:
    with patch("app.core.config.settings.GEMINI_API_KEY", ""):
        resp = await client.post(
            "/api/v1/admin/content/exercises/generate-batch",
            headers=admin_headers,
            json={
                "skill_id": str(reading_skill.id),
                "number_of_questions": 3,
                "force_simulation": False,
            },
        )
        assert resp.status_code == 500
        data = resp.json()
        assert data["error"]["code"] == "AI_PROVIDER_KEY_MISSING"


# ---------------------------------------------------------------------------
# Test 14: Prompt Building & Batch Generation with Specific subskill_ids
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_build_prompt_with_specific_subskills(
    db_session: AsyncSession,
    canonical_parent_skill: Skill,
) -> None:
    # Query subskills belonging to the parent
    stmt = select(Skill).where(Skill.parent_id == canonical_parent_skill.id)
    subskills = list((await db_session.execute(stmt)).scalars().all())
    assert len(subskills) >= 2

    chosen_subskill = subskills[0]
    excluded_subskill = subskills[1]

    req = AIBatchQuestionGenerationRequest(
        skill_id=canonical_parent_skill.id,
        number_of_questions=4,
        cefr_min_level="B1",
        cefr_max_level="B2",
        generate_for_subskills=True,
        subskill_ids=[chosen_subskill.id],
    )

    (
        _skill,
        target_subskills,
        _cat,
        _,
        user_prompt,
    ) = await AIExerciseGenerationService.build_batch_question_prompt(db_session, req)

    assert len(target_subskills) == 1
    assert target_subskills[0].id == chosen_subskill.id
    assert "exclusivement sur les sous-compétences canoniques cibles suivantes" in user_prompt
    assert chosen_subskill.code in user_prompt
    assert excluded_subskill.code not in user_prompt


@pytest.mark.asyncio
async def test_build_prompt_with_invalid_subskill_id_raises_422(
    db_session: AsyncSession,
    canonical_parent_skill: Skill,
) -> None:
    fake_sub_id = uuid.uuid4()
    req = AIBatchQuestionGenerationRequest(
        skill_id=canonical_parent_skill.id,
        number_of_questions=4,
        generate_for_subskills=True,
        subskill_ids=[fake_sub_id],
    )

    with pytest.raises(AppException) as exc_info:
        await AIExerciseGenerationService.build_batch_question_prompt(db_session, req)

    assert exc_info.value.status_code == 422
    assert exc_info.value.code == "INVALID_SUBSKILL_RELATION"


@pytest.mark.asyncio
async def test_batch_generate_api_with_specific_subskills_simulation(
    client: AsyncClient,
    admin_headers: dict[str, str],
    db_session: AsyncSession,
    canonical_parent_skill: Skill,
) -> None:
    stmt = select(Skill).where(Skill.parent_id == canonical_parent_skill.id)
    subskills = list((await db_session.execute(stmt)).scalars().all())
    chosen_sub = subskills[0]

    resp = await client.post(
        "/api/v1/admin/content/exercises/generate-batch",
        headers=admin_headers,
        json={
            "skill_id": str(canonical_parent_skill.id),
            "number_of_questions": 4,
            "generate_for_subskills": True,
            "subskill_ids": [str(chosen_sub.id)],
            "force_simulation": True,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_generated"] == 4
    exercises = data["import_payload"]["exercises"]
    for ex in exercises:
        # All simulated exercises should have the chosen subskill
        assert ex["taxonomy"]["subskill"] == chosen_sub.code
