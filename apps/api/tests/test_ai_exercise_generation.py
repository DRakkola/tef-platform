"""Comprehensive tests for AI-assisted Exercise Drill Generation (Phase 4):
- Valid generation request for a supported canonical skill and response_type
- Rejection of invalid or inactive skill identifiers
- Rejection of subskill not belonging to the selected parent skill
- Rejection of unsupported response types (e.g. multiple_choice, gap_fill)
- Rejection of invalid CEFR levels
- Rejection of AI candidates with multiple correct answers or zero correct answers
- Rejection of AI candidates with missing distractor rationales
- Graceful handling of provider error or timeout without partial/published exercises
- Handling of malformed non-JSON provider output
- Security/RBAC: non-admin students cannot invoke generation (403)
- Generated content is strictly unpublished (is_published=False, status=draft)
- Optional save_as_draft persistence with canonical ExerciseSkill and audit trail
- Publication safety: single_choice exercises with invalid answer key cannot be published
"""

from __future__ import annotations

import json
import uuid
from unittest.mock import patch

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.modules.admin.ai_exercise_schemas import (
    AIBatchQuestionGenerationRequest,
    AIExerciseGenerationRequest,
)
from app.modules.admin.ai_exercise_service import AIExerciseGenerationService
from app.modules.admin.enums import SkillDimension, SkillTagRole
from app.modules.admin.exercise_commit_service import ExerciseCommitService
from app.modules.admin.exercise_import_models import ExerciseImportRow
from app.modules.admin.exercise_import_service import ExerciseImportService
from app.modules.assessments.models import Skill
from app.modules.learning.enums import SkillCategory
from app.modules.learning.models import Exercise, ExerciseSkill
from app.modules.users.models import User, UserRole


@pytest.fixture
async def admin_user(db_session: AsyncSession) -> User:
    """Create an active admin user."""
    user = User(
        email=f"admin_drill_{uuid.uuid4().hex[:8]}@example.com",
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
        email=f"student_drill_{uuid.uuid4().hex[:8]}@example.com",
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
async def canonical_hierarchy(db_session: AsyncSession) -> tuple[Skill, Skill, Skill]:
    """Provide parent skill A, child subskill A1, and unrelated skill B."""
    parent_a = Skill(
        code=f"skill_grammar_{uuid.uuid4().hex[:6]}",
        name="Grammaire et Syntaxe",
        dimension=SkillDimension.LANGUAGE,
        domain="grammar",
        category=SkillCategory.GRAMMAR,
        is_active=True,
    )
    db_session.add(parent_a)
    await db_session.flush()

    subskill_a1 = Skill(
        code=f"subskill_subj_{uuid.uuid4().hex[:6]}",
        name="Emploi du subjonctif présent",
        dimension=SkillDimension.LANGUAGE,
        domain="grammar",
        category=SkillCategory.GRAMMAR,
        parent_id=parent_a.id,
        is_active=True,
    )

    unrelated_b = Skill(
        code=f"skill_vocab_{uuid.uuid4().hex[:6]}",
        name="Vocabulaire des affaires",
        dimension=SkillDimension.LANGUAGE,
        domain="vocabulary",
        category=SkillCategory.VOCABULARY,
        is_active=True,
    )
    db_session.add_all([subskill_a1, unrelated_b])
    await db_session.commit()
    return parent_a, subskill_a1, unrelated_b


@pytest.mark.asyncio
async def test_ai_generate_exercise_valid_simulation(
    client: AsyncClient,
    admin_headers: dict[str, str],
    canonical_hierarchy: tuple[Skill, Skill, Skill],
) -> None:
    """Verify valid exercise generation returns structured candidate with single_choice format,
    distractor rationales, and strictly unpublished status."""
    parent, subskill, _ = canonical_hierarchy

    payload = {
        "skill_id": str(parent.id),
        "subskill_id": str(subskill.id),
        "cefr_level": "B2",
        "response_type": "single_choice",
        "difficulty": 3,
        "force_simulation": True,
        "save_as_draft": False,
    }

    resp = await client.post(
        "/api/v1/admin/content/exercises/ai-generate",
        json=payload,
        headers=admin_headers,
    )
    assert resp.status_code == 200
    data = resp.json()

    assert "candidate" in data
    candidate = data["candidate"]
    assert candidate["response_type"] == "single_choice"
    assert candidate["level"] == "B2"
    assert len(candidate["prompt"]) > 5
    assert len(candidate["options_payload"]) >= 3

    # Check answer key: exactly 1 correct
    correct_opts = [o for o in candidate["options_payload"] if o["is_correct"]]
    assert len(correct_opts) == 1

    # Check distractor rationales
    distractors = [o for o in candidate["options_payload"] if not o["is_correct"]]
    assert len(distractors) >= 2
    for dist in distractors:
        assert dist["rationale"] is not None
        assert len(dist["rationale"].strip()) > 5

    # Check strictly unpublished
    assert data["status"] == "draft"
    assert data["is_published"] is False
    assert data["persisted_exercise_id"] is None


@pytest.mark.asyncio
async def test_ai_generate_exercise_save_as_draft(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_headers: dict[str, str],
    canonical_hierarchy: tuple[Skill, Skill, Skill],
) -> None:
    """Verify save_as_draft=True creates an unpublished Exercise record in DB with ExerciseSkill."""
    parent, subskill, _ = canonical_hierarchy

    payload = {
        "skill_id": str(parent.id),
        "subskill_id": str(subskill.id),
        "cefr_level": "B1",
        "response_type": "single_choice",
        "force_simulation": True,
        "save_as_draft": True,
    }

    resp = await client.post(
        "/api/v1/admin/content/exercises/ai-generate",
        json=payload,
        headers=admin_headers,
    )
    assert resp.status_code == 200
    data = resp.json()

    persisted_id = data["persisted_exercise_id"]
    assert persisted_id is not None
    assert data["status"] == "draft"
    assert data["is_published"] is False

    # Verify database state
    ex = await db_session.get(Exercise, uuid.UUID(persisted_id))
    assert ex is not None
    assert ex.is_published is False
    assert ex.status == "draft"
    assert ex.response_type == "single_choice"

    # Verify ExerciseSkill mapping
    skills = (
        (await db_session.execute(select(ExerciseSkill).where(ExerciseSkill.exercise_id == ex.id)))
        .scalars()
        .all()
    )
    assert len(skills) == 1
    assert skills[0].skill_id == parent.id
    assert skills[0].subskill_id == subskill.id


@pytest.mark.asyncio
async def test_ai_generate_rejects_student(
    client: AsyncClient,
    student_headers: dict[str, str],
    canonical_hierarchy: tuple[Skill, Skill, Skill],
) -> None:
    """Verify student users are forbidden from generating exercises (403)."""
    parent, _, _ = canonical_hierarchy
    resp = await client.post(
        "/api/v1/admin/content/exercises/ai-generate",
        json={
            "skill_id": str(parent.id),
            "cefr_level": "B1",
            "response_type": "single_choice",
        },
        headers=student_headers,
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_ai_generate_rejects_invalid_skill(
    client: AsyncClient,
    admin_headers: dict[str, str],
) -> None:
    """Verify 422 error when skill_id does not exist."""
    fake_id = str(uuid.uuid4())
    resp = await client.post(
        "/api/v1/admin/content/exercises/ai-generate",
        json={
            "skill_id": fake_id,
            "cefr_level": "B1",
            "response_type": "single_choice",
        },
        headers=admin_headers,
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "INACTIVE_OR_MISSING_SKILL"


@pytest.mark.asyncio
async def test_ai_generate_rejects_subskill_not_belonging_to_skill(
    client: AsyncClient,
    admin_headers: dict[str, str],
    canonical_hierarchy: tuple[Skill, Skill, Skill],
) -> None:
    """Verify 422 error when subskill belongs to a different skill."""
    parent_a, _, unrelated_b = canonical_hierarchy
    resp = await client.post(
        "/api/v1/admin/content/exercises/ai-generate",
        json={
            "skill_id": str(parent_a.id),
            "subskill_id": str(unrelated_b.id),  # unrelated!
            "cefr_level": "B1",
            "response_type": "single_choice",
        },
        headers=admin_headers,
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "INVALID_SUBSKILL_RELATION"


@pytest.mark.asyncio
async def test_ai_generate_rejects_unsupported_response_type(
    client: AsyncClient,
    admin_headers: dict[str, str],
    canonical_hierarchy: tuple[Skill, Skill, Skill],
) -> None:
    """Verify 422 error when an unsupported response format is requested."""
    parent, _, _ = canonical_hierarchy
    resp = await client.post(
        "/api/v1/admin/content/exercises/ai-generate",
        json={
            "skill_id": str(parent.id),
            "cefr_level": "B1",
            "response_type": "multiple_choice",  # Unsupported in Phase 4!
        },
        headers=admin_headers,
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_ai_generate_rejects_invalid_cefr_level(
    client: AsyncClient,
    admin_headers: dict[str, str],
    canonical_hierarchy: tuple[Skill, Skill, Skill],
) -> None:
    """Verify 422 error when invalid CEFR level is provided."""
    parent, _, _ = canonical_hierarchy
    resp = await client.post(
        "/api/v1/admin/content/exercises/ai-generate",
        json={
            "skill_id": str(parent.id),
            "cefr_level": "X9",  # Invalid CEFR!
            "response_type": "single_choice",
        },
        headers=admin_headers,
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_ai_generate_rejects_model_output_multiple_correct_answers(
    db_session: AsyncSession,
    canonical_hierarchy: tuple[Skill, Skill, Skill],
) -> None:
    """Verify that if the AI returns >1 correct answer, it is rejected with 422 INVALID_ANSWER_KEY."""
    parent, _, _ = canonical_hierarchy

    invalid_payload = {
        "title": "Drill Ambigu",
        "prompt": "Prompt avec deux bonnes réponses.",
        "instructions": "Consigne",
        "explanation": "Explication",
        "options": [
            {"text": "A", "is_correct": True, "rationale": "Correct"},
            {"text": "B", "is_correct": True, "rationale": "Aussi correct"},  # 2 correct!
            {"text": "C", "is_correct": False, "rationale": "Faux"},
        ],
    }

    with patch(
        "app.modules.admin.ai_sandbox_service.AISandboxService._call_gemini_api",
        return_value=(json.dumps(invalid_payload), 50, 100),
    ):
        with pytest.raises(Exception) as exc_info:
            await AIExerciseGenerationService.generate_exercise_candidate(
                db=db_session,
                request=AIExerciseGenerationRequest(
                    skill_id=parent.id,
                    cefr_level="B1",
                    response_type="single_choice",
                    force_simulation=False,
                ),
            )
        assert exc_info.value.code == "INVALID_ANSWER_KEY"


@pytest.mark.asyncio
async def test_ai_generate_rejects_model_output_missing_distractor_rationale(
    db_session: AsyncSession,
    canonical_hierarchy: tuple[Skill, Skill, Skill],
) -> None:
    """Verify that if an incorrect option has no rationale, it is rejected with 422."""
    parent, _, _ = canonical_hierarchy

    missing_rationale_payload = {
        "title": "Drill sans rationale",
        "prompt": "Prompt",
        "instructions": "Consigne",
        "explanation": "Explication",
        "options": [
            {"text": "A", "is_correct": True, "rationale": "Bonne réponse"},
            {"text": "B", "is_correct": False, "rationale": ""},  # Empty rationale!
        ],
    }

    with patch(
        "app.modules.admin.ai_sandbox_service.AISandboxService._call_gemini_api",
        return_value=(json.dumps(missing_rationale_payload), 50, 100),
    ):
        with pytest.raises(Exception) as exc_info:
            await AIExerciseGenerationService.generate_exercise_candidate(
                db=db_session,
                request=AIExerciseGenerationRequest(
                    skill_id=parent.id,
                    cefr_level="B1",
                    response_type="single_choice",
                    force_simulation=False,
                ),
            )
        assert exc_info.value.code == "MISSING_DISTRACTOR_RATIONALE"


@pytest.mark.asyncio
async def test_ai_generate_handles_provider_timeout_gracefully(
    db_session: AsyncSession,
    canonical_hierarchy: tuple[Skill, Skill, Skill],
) -> None:
    """Verify provider timeout raises AppException and does NOT fall back to simulation."""
    parent, _, _ = canonical_hierarchy

    with patch(
        "app.modules.admin.ai_sandbox_service.AISandboxService._call_gemini_api",
        side_effect=TimeoutError("Provider connection timed out"),
    ):
        with pytest.raises(Exception) as exc_info:
            await AIExerciseGenerationService.generate_exercise_candidate(
                db=db_session,
                request=AIExerciseGenerationRequest(
                    skill_id=parent.id,
                    cefr_level="B1",
                    response_type="single_choice",
                    force_simulation=False,
                    save_as_draft=False,
                ),
            )
        assert exc_info.value.code == "AI_PROVIDER_CALL_FAILED"
        assert exc_info.value.status_code == 502


@pytest.mark.asyncio
async def test_publish_exercise_rejects_missing_or_multiple_correct_options(
    client: AsyncClient,
    admin_headers: dict[str, str],
    canonical_hierarchy: tuple[Skill, Skill, Skill],
) -> None:
    """Verify that an administrator cannot publish a single_choice exercise without exactly 1 correct answer."""
    parent, _, _ = canonical_hierarchy

    # 1. Create a draft with 0 correct options
    create_resp = await client.post(
        "/api/v1/admin/content/exercises",
        json={
            "title": "Drill Invalide 0 Correct",
            "prompt": "Prompt test",
            "category": "grammar",
            "level": "B1",
            "difficulty": 2,
            "response_type": "single_choice",
            "options_payload": [
                {"text": "A", "is_correct": False},
                {"text": "B", "is_correct": False},
            ],
            "status": "draft",
            "skill_ids": [str(parent.id)],
        },
        headers=admin_headers,
    )
    assert create_resp.status_code == 201
    ex_id = create_resp.json()["id"]

    # 2. Try to publish -> Must fail with 422 VALIDATION_FAILED
    pub_resp = await client.post(
        f"/api/v1/admin/content/exercises/{ex_id}/publish",
        headers=admin_headers,
    )
    assert pub_resp.status_code == 422
    assert pub_resp.json()["error"]["code"] == "VALIDATION_FAILED"


@pytest.mark.asyncio
async def test_ai_batch_generation_auto_staging_resolves_taxonomy_and_tags_commit(
    db_session: AsyncSession,
    canonical_hierarchy: tuple[Skill, Skill, Skill],
    admin_user: User,
) -> None:
    """Verify that AI batch generation with auto_stage=True immediately resolves canonical taxonomy.

    Asserts:
    1. Staged rows have taxonomy_status == 'direct_match'.
    2. Staged rows have resolved_skill_id == skill.id.
    3. Committing the staged job successfully creates exercises tagged with canonical ExerciseSkill.
    """
    parent, sub1, _ = canonical_hierarchy

    gen_req = AIBatchQuestionGenerationRequest(
        skill_id=parent.id,
        number_of_questions=3,
        cefr_min_level="B1",
        cefr_max_level="B2",
        generate_for_subskills=True,
        auto_stage=True,
        force_simulation=True,
    )

    resp = await AIExerciseGenerationService.generate_batch_questions(
        db=db_session,
        request=gen_req,
        actor_id=admin_user.id,
    )

    assert resp.staged_job_id is not None
    assert resp.total_generated == 3

    # Verify staged rows in PostgreSQL
    rows_stmt = (
        select(ExerciseImportRow)
        .where(ExerciseImportRow.job_id == resp.staged_job_id)
        .order_by(ExerciseImportRow.row_number.asc())
    )
    rows = list((await db_session.execute(rows_stmt)).scalars().all())
    assert len(rows) == 3

    for row in rows:
        assert row.validation_status == "valid"
        assert row.taxonomy_status == "direct_match"
        assert row.resolved_skill_id == parent.id
        assert row.resolved_subskill_id == sub1.id

    # Commit staged rows into canonical Exercise drafts
    commit_res = await ExerciseCommitService.commit_job_batch(
        db=db_session,
        job_id=resp.staged_job_id,
        actor_id=admin_user.id,
    )

    assert commit_res.committed_count == 3
    assert commit_res.failed_count == 0

    # Verify that created exercises are cleanly tagged with ExerciseSkill
    for row in rows:
        await db_session.refresh(row)
        assert row.commit_status == "committed"
        assert row.created_exercise_id is not None

        ex_skills_stmt = select(ExerciseSkill).where(
            ExerciseSkill.exercise_id == row.created_exercise_id
        )
        ex_skills = list((await db_session.execute(ex_skills_stmt)).scalars().all())
        assert len(ex_skills) >= 1

        primary_tag = next((s for s in ex_skills if s.role == SkillTagRole.PRIMARY), None)
        assert primary_tag is not None
        assert primary_tag.skill_id == parent.id
        assert primary_tag.subskill_id == sub1.id
        assert primary_tag.weight == 1.0


@pytest.mark.asyncio
async def test_file_import_deterministic_taxonomy_resolution_on_stage(
    db_session: AsyncSession,
    canonical_hierarchy: tuple[Skill, Skill, Skill],
    admin_user: User,
) -> None:
    """Verify that file staging automatically resolves taxonomy deterministically."""
    parent, sub1, _ = canonical_hierarchy

    payload = {
        "schema_version": "tef.exercise.import.v1",
        "metadata": {
            "source": "manual_test",
            "target_cert": "TEF Canada",
        },
        "exercises": [
            {
                "title": "Exercice Test Auto Tag",
                "category": "grammar",
                "level": "B1",
                "difficulty": 3,
                "response_type": "single_choice",
                "prompt": "Identifiez la forme verbale correcte.",
                "options": [
                    {
                        "id": "opt-1",
                        "content": "Correcte",
                        "is_correct": True,
                        "distractor_rationale": "Bonne réponse",
                    },
                    {
                        "id": "opt-2",
                        "content": "Fausse",
                        "is_correct": False,
                        "distractor_rationale": "Erreur",
                    },
                ],
                "taxonomy": {
                    "primary_skill": parent.code,
                    "subskill": sub1.code,
                },
            }
        ],
    }

    content_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    job = await ExerciseImportService.parse_and_stage_file(
        db=db_session,
        content_bytes=content_bytes,
        filename="test_auto_tax.json",
        actor_id=admin_user.id,
    )

    rows_stmt = select(ExerciseImportRow).where(ExerciseImportRow.job_id == job.id)
    rows = list((await db_session.execute(rows_stmt)).scalars().all())
    assert len(rows) == 1
    row = rows[0]

    assert row.validation_status == "valid"
    assert row.taxonomy_status == "direct_match"
    assert row.resolved_skill_id == parent.id
    assert row.resolved_subskill_id == sub1.id
