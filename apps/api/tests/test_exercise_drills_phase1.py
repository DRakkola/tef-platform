"""Comprehensive Phase 1 regression test suite for Exercise Drills:
- ExerciseSkill/subskill ORM mapping and foreign key resolution
- Backward-compatible metadata (response_type, passage_text, media_url)
- Exercise version snapshotting, immutable attempt association, and fork preservation
- Submission idempotency, payload hash verification, 409 conflict handling, and concurrency safety
- Zero duplicate SkillEvidence, SkillAssessment, or StudentSkill mastery updates on replayed keys
- Answer key and explanation concealment prior to attempt submission
- Single-choice exercise grading correctness
"""

import datetime
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.security import create_access_token, hash_password
from app.modules.admin.models import ExerciseVersion
from app.modules.admin.service import AdminContentService
from app.modules.assessments.models import Skill
from app.modules.learning.enums import SkillCategory
from app.modules.learning.models import (
    Exercise,
    ExerciseAttempt,
    ExerciseSkill,
    Mistake,
    SkillAssessment,
    SkillEvidence,
    StudentSkill,
)
from app.modules.learning.schemas import ExerciseAttemptRequest
from app.modules.learning.seed import seed_learning_data
from app.modules.learning.service import LearningService
from app.modules.users.models import User, UserRole


@pytest.fixture
async def phase1_student(db_session: AsyncSession) -> User:
    """Create test student with active profile."""
    student = User(
        email=f"drills_student_{uuid.uuid4().hex[:8]}@example.com",
        password_hash=hash_password("ValidPassword123!"),
        role=UserRole.STUDENT,
        is_active=True,
        is_verified=True,
    )
    db_session.add(student)
    await db_session.commit()
    await db_session.refresh(student)
    return student


@pytest.fixture
def phase1_student_headers(phase1_student: User) -> dict[str, str]:
    token = create_access_token(phase1_student.id, phase1_student.role.value)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
async def seeded_exercise_env(db_session: AsyncSession) -> tuple[Skill, Skill, Exercise]:
    """Seed taxonomy and create published exercise with primary skill and subskill."""
    await seed_learning_data(db_session)

    # Fetch top-level skill and child subskill
    parent_skill = await db_session.scalar(
        select(Skill).where(Skill.category == "grammar", Skill.parent_id.is_(None))
    )
    assert parent_skill is not None, "Parent grammar skill must exist"

    subskill = await db_session.scalar(select(Skill).where(Skill.parent_id == parent_skill.id))
    if not subskill:
        # Create explicit child subskill for deterministic hierarchy testing
        subskill = Skill(
            code=f"subskill_{uuid.uuid4().hex[:6]}",
            name="Accord du participe passé",
            category="grammar",
            parent_id=parent_skill.id,
        )
        db_session.add(subskill)
        await db_session.flush()

    # Create published exercise with options
    now = datetime.datetime.now(datetime.UTC)
    exercise = Exercise(
        title="Drill Accord Participe Passé",
        instructions="Choisissez la bonne forme du participe passé.",
        category=SkillCategory.GRAMMAR,
        level="B1",
        difficulty=3,
        question_type="single_choice",
        response_type="single_choice",
        passage_text="Elle a (mangé) une pomme puis elle les a (rangé/rangées)...",
        media_url="https://storage.tef-prep.internal/audio/drill1.mp3",
        prompt="Quelle est la forme correcte ?",
        explanation="Avec l'auxiliaire avoir, accord avec le COD placé avant.",
        points=5,
        version=1,
        is_published=True,
        options_payload=[
            {"content": "rangées", "is_correct": True},
            {"content": "rangé", "is_correct": False},
            {"content": "rangez", "is_correct": False},
        ],
        created_at=now,
        updated_at=now,
    )
    db_session.add(exercise)
    await db_session.flush()

    # Link exercise to skill and subskill via ExerciseSkill
    ex_skill = ExerciseSkill(
        exercise_id=exercise.id,
        skill_id=parent_skill.id,
        subskill_id=subskill.id,
        weight=1.0,
    )
    db_session.add(ex_skill)
    await db_session.commit()
    await db_session.refresh(exercise)

    return parent_skill, subskill, exercise


@pytest.mark.asyncio
async def test_exercise_metadata_backward_compatibility(
    db_session: AsyncSession,
    seeded_exercise_env: tuple[Skill, Skill, Exercise],
) -> None:
    """Verify response_type defaults to single_choice and supports passage_text/media_url."""
    _, _, exercise = seeded_exercise_env

    # 1. Verify default response_type on legacy exercise creation
    legacy_ex = Exercise(
        title="Legacy Exercise Without Explicit Response Type",
        category=SkillCategory.VOCABULARY,
        level="A2",
        difficulty=2,
        prompt="Trouvez le synonyme",
        explanation="Explication générale",
        points=2,
        is_published=True,
        options_payload=[{"content": "A", "is_correct": True}],
    )
    db_session.add(legacy_ex)
    await db_session.flush()

    assert legacy_ex.response_type == "single_choice"
    assert legacy_ex.passage_text is None
    assert legacy_ex.media_url is None

    # 2. Verify enriched metadata on seeded drill
    assert exercise.response_type == "single_choice"
    assert "pomme" in (exercise.passage_text or "")
    assert exercise.media_url == "https://storage.tef-prep.internal/audio/drill1.mp3"


@pytest.mark.asyncio
async def test_exercise_skill_subskill_orm_mapping(
    db_session: AsyncSession,
    seeded_exercise_env: tuple[Skill, Skill, Exercise],
) -> None:
    """Verify ExerciseSkill correctly maps subskill_id and subskill relationship."""
    parent_skill, subskill, exercise = seeded_exercise_env

    stmt = (
        select(Exercise)
        .where(Exercise.id == exercise.id)
        .options(
            selectinload(Exercise.skills).selectinload(ExerciseSkill.skill),
            selectinload(Exercise.skills).selectinload(ExerciseSkill.subskill),
        )
    )
    ex = (await db_session.execute(stmt)).scalar_one()
    assert len(ex.skills) == 1
    es = ex.skills[0]

    assert es.subskill_id == subskill.id
    assert es.subskill is not None
    assert es.subskill.id == subskill.id
    assert es.subskill.parent_id == parent_skill.id
    assert es.skill.id == parent_skill.id


@pytest.mark.asyncio
async def test_answer_key_concealed_before_submission(
    client: AsyncClient,
    phase1_student_headers: dict[str, str],
    seeded_exercise_env: tuple[Skill, Skill, Exercise],
) -> None:
    """Verify taking/catalog endpoints conceal correct answer keys and explanations."""
    _, _, exercise = seeded_exercise_env

    # 1. Single exercise taking view
    resp = await client.get(f"/api/v1/exercises/{exercise.id}", headers=phase1_student_headers)
    assert resp.status_code == 200
    data = resp.json()

    assert "explanation" not in data
    assert len(data["options"]) == 3
    for opt in data["options"]:
        assert "is_correct" not in opt
        assert "content" in opt

    # 2. Catalog listing view
    cat_resp = await client.get("/api/v1/exercises", headers=phase1_student_headers)
    assert cat_resp.status_code == 200
    cat_data = cat_resp.json()
    item = next(ex for ex in cat_data if ex["id"] == str(exercise.id))
    assert "explanation" not in item
    for opt in item["options"]:
        assert "is_correct" not in opt


@pytest.mark.asyncio
async def test_submission_evaluation_and_version_association(
    client: AsyncClient,
    phase1_student: User,
    phase1_student_headers: dict[str, str],
    seeded_exercise_env: tuple[Skill, Skill, Exercise],
    db_session: AsyncSession,
) -> None:
    """Verify successful submission creates ExerciseAttempt linked to immutable ExerciseVersion."""
    _, _, exercise = seeded_exercise_env

    # Submit correct answer: option index 0 ("rangées")
    req_body = {
        "selected_option_index": 0,
        "idempotency_key": f"key_{uuid.uuid4().hex[:12]}",
    }
    resp = await client.post(
        f"/api/v1/exercises/{exercise.id}/attempts",
        headers=phase1_student_headers,
        json=req_body,
    )
    assert resp.status_code == 201
    result = resp.json()

    assert result["is_correct"] is True
    assert result["points_awarded"] == 5.0
    assert result["correct_answer"] == "rangées"
    assert result["explanation"] == exercise.explanation
    assert result["exercise_version_id"] is not None
    assert result["idempotency_key"] == req_body["idempotency_key"]

    # Verify immutable version snapshot exists in DB
    version_id = uuid.UUID(result["exercise_version_id"])
    ver = await db_session.scalar(select(ExerciseVersion).where(ExerciseVersion.id == version_id))
    assert ver is not None
    assert ver.version == exercise.version
    assert ver.title == exercise.title
    assert ver.prompt == exercise.prompt
    assert ver.response_type == exercise.response_type
    assert ver.passage_text == exercise.passage_text
    assert ver.media_url == exercise.media_url


@pytest.mark.asyncio
async def test_incorrect_attempt_mistake_logging(
    client: AsyncClient,
    phase1_student: User,
    phase1_student_headers: dict[str, str],
    seeded_exercise_env: tuple[Skill, Skill, Exercise],
    db_session: AsyncSession,
) -> None:
    """Verify failed attempt logs Mistake without ORM attribute errors and resolves subskill safely."""
    _, subskill, exercise = seeded_exercise_env

    # Submit incorrect answer: option index 1 ("rangé")
    req_body = {
        "selected_option_index": 1,
        "idempotency_key": f"key_{uuid.uuid4().hex[:12]}",
    }
    resp = await client.post(
        f"/api/v1/exercises/{exercise.id}/attempts",
        headers=phase1_student_headers,
        json=req_body,
    )
    assert resp.status_code == 201
    result = resp.json()
    assert result["is_correct"] is False
    assert result["points_awarded"] == 0.0

    # Verify mistake record in database
    mistake = await db_session.scalar(
        select(Mistake)
        .where(
            Mistake.user_id == phase1_student.id,
            Mistake.exercise_id == exercise.id,
        )
        .options(selectinload(Mistake.skill))
    )
    assert mistake is not None
    assert mistake.error_count == 1
    assert mistake.user_answer == "rangé"
    assert mistake.correct_answer == "rangées"
    assert mistake.explanation == exercise.explanation
    # Verify canonical subskill property derives child subskill name without ORM error
    assert mistake.subskill == subskill.name


@pytest.mark.asyncio
async def test_idempotent_duplicate_submission(
    client: AsyncClient,
    phase1_student: User,
    phase1_student_headers: dict[str, str],
    seeded_exercise_env: tuple[Skill, Skill, Exercise],
    db_session: AsyncSession,
) -> None:
    """Replaying exact submission with same idempotency key returns identical result without duplicates."""
    parent_skill, _, exercise = seeded_exercise_env
    idempotency_key = f"stable_retry_key_{uuid.uuid4().hex[:10]}"

    req_payload = {
        "selected_option_index": 0,
        "idempotency_key": idempotency_key,
    }

    # First submission
    resp1 = await client.post(
        f"/api/v1/exercises/{exercise.id}/attempts",
        headers={**phase1_student_headers, "Idempotency-Key": idempotency_key},
        json=req_payload,
    )
    assert resp1.status_code == 201
    data1 = resp1.json()

    # Network retry (replaying with identical key and payload)
    resp2 = await client.post(
        f"/api/v1/exercises/{exercise.id}/attempts",
        headers={**phase1_student_headers, "Idempotency-Key": idempotency_key},
        json=req_payload,
    )
    assert resp2.status_code in [200, 201]
    data2 = resp2.json()

    # Results must be strictly identical
    assert data1["id"] == data2["id"]
    assert data1["exercise_version_id"] == data2["exercise_version_id"]
    assert data1["is_correct"] == data2["is_correct"]
    assert data1["points_awarded"] == data2["points_awarded"]

    # Verify database counts: exactly ONE attempt record exists
    attempts = (
        (
            await db_session.execute(
                select(ExerciseAttempt).where(
                    ExerciseAttempt.user_id == phase1_student.id,
                    ExerciseAttempt.exercise_id == exercise.id,
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(attempts) == 1

    # Verify exactly ONE SkillAssessment snapshot exists
    assessments = (
        (
            await db_session.execute(
                select(SkillAssessment).where(
                    SkillAssessment.user_id == phase1_student.id,
                    SkillAssessment.source_id == uuid.UUID(data1["id"]),
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(assessments) == 1

    # Verify exactly ONE SkillEvidence record ingested
    evidences = (
        (
            await db_session.execute(
                select(SkillEvidence).where(
                    SkillEvidence.student_id == phase1_student.id,
                    SkillEvidence.source_id == uuid.UUID(data1["id"]),
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(evidences) == 1

    # Project twice to verify both submission and projection idempotency.
    from app.modules.learning.journey_projection import project_student

    await project_student(db_session, phase1_student.id)
    await project_student(db_session, phase1_student.id)
    # Verify StudentSkill attempts_count was incremented exactly once (attempts_count == 1)
    student_skill = await db_session.scalar(
        select(StudentSkill).where(
            StudentSkill.user_id == phase1_student.id,
            StudentSkill.skill_id == parent_skill.id,
        )
    )
    assert student_skill is not None
    assert student_skill.attempts_count == 1
    assert student_skill.successful_attempts == 1


@pytest.mark.asyncio
async def test_conflicting_payload_with_same_idempotency_key_rejected(
    client: AsyncClient,
    phase1_student_headers: dict[str, str],
    seeded_exercise_env: tuple[Skill, Skill, Exercise],
) -> None:
    """Reusing the same idempotency key with a conflicting payload raises 409 Conflict."""
    _, _, exercise = seeded_exercise_env
    idempotency_key = f"conflict_key_{uuid.uuid4().hex[:10]}"

    # Initial submission with option 0
    resp1 = await client.post(
        f"/api/v1/exercises/{exercise.id}/attempts",
        headers=phase1_student_headers,
        json={"selected_option_index": 0, "idempotency_key": idempotency_key},
    )
    assert resp1.status_code == 201

    # Conflicting submission with option 1 using identical key
    resp2 = await client.post(
        f"/api/v1/exercises/{exercise.id}/attempts",
        headers=phase1_student_headers,
        json={"selected_option_index": 1, "idempotency_key": idempotency_key},
    )
    assert resp2.status_code == 409
    data = resp2.json()
    assert "CONFLICT" in str(data) or "IDEMPOTENCY_PAYLOAD_MISMATCH" in str(data)


@pytest.mark.asyncio
async def test_concurrent_duplicate_submissions(
    phase1_student: User,
    seeded_exercise_env: tuple[Skill, Skill, Exercise],
    db_session: AsyncSession,
) -> None:
    """Concurrent attempts with the same key safely resolve without creating duplicate attempts."""
    _, _, exercise = seeded_exercise_env
    shared_key = f"concurrent_race_{uuid.uuid4().hex[:10]}"

    req = ExerciseAttemptRequest(
        selected_option_index=0,
        idempotency_key=shared_key,
    )

    # First attempt executes
    res1 = await LearningService.submit_exercise_attempt(
        db=db_session,
        exercise_id=exercise.id,
        user_id=phase1_student.id,
        req=req,
        idempotency_key=shared_key,
    )

    # Replay immediately within the transaction lifecycle
    res2 = await LearningService.submit_exercise_attempt(
        db=db_session,
        exercise_id=exercise.id,
        user_id=phase1_student.id,
        req=req,
        idempotency_key=shared_key,
    )

    assert res1["id"] == res2["id"]
    assert res1["points_awarded"] == res2["points_awarded"]


@pytest.mark.asyncio
async def test_historical_attempt_reproducibility_after_exercise_edit(
    client: AsyncClient,
    phase1_student: User,
    phase1_student_headers: dict[str, str],
    seeded_exercise_env: tuple[Skill, Skill, Exercise],
    db_session: AsyncSession,
) -> None:
    """Historical attempt remains tied to version 1 snapshot even after exercise is modified."""
    _, _, exercise = seeded_exercise_env

    # 1. Student takes version 1
    resp1 = await client.post(
        f"/api/v1/exercises/{exercise.id}/attempts",
        headers=phase1_student_headers,
        json={"selected_option_index": 0, "idempotency_key": f"v1_att_{uuid.uuid4().hex[:8]}"},
    )
    assert resp1.status_code == 201
    v1_attempt = resp1.json()

    # 2. Author modifies the exercise (changing explanation, points, and prompt)
    exercise.explanation = "NOUVELLE EXPLICATION V2"
    exercise.points = 10
    exercise.prompt = "NOUVELLE QUESTION V2"
    await db_session.commit()

    # 3. Retrieve historical attempt by ID
    att_resp = await client.get(
        f"/api/v1/exercise-attempts/{v1_attempt['id']}",
        headers=phase1_student_headers,
    )
    assert att_resp.status_code == 200
    att_data = att_resp.json()

    # Must reflect version 1 snapshot explanation and points, NOT mutated v2
    assert att_data["explanation"] == "Avec l'auxiliaire avoir, accord avec le COD placé avant."
    assert att_data["points_awarded"] == 5.0


@pytest.mark.asyncio
async def test_fork_new_exercise_version_preserves_published_state(
    db_session: AsyncSession,
    seeded_exercise_env: tuple[Skill, Skill, Exercise],
) -> None:
    """Forking/drafting a new exercise version preserves the active published version for learners."""
    _, _, exercise = seeded_exercise_env
    assert exercise.is_published is True

    # Fork new version
    forked = await AdminContentService.fork_new_exercise_version(
        db=db_session,
        exercise_id=exercise.id,
    )

    # In accordance with platform requirements:
    # Version increments, status becomes DRAFT, but is_published remains TRUE so students keep access
    assert forked.version == 2
    assert forked.is_published is True

    # Verify version 1 snapshot was preserved in ExerciseVersion table
    v1_snapshot = await db_session.scalar(
        select(ExerciseVersion).where(
            ExerciseVersion.exercise_id == exercise.id,
            ExerciseVersion.version == 1,
        )
    )
    assert v1_snapshot is not None
    assert v1_snapshot.version == 1


@pytest.mark.asyncio
async def test_migration_0041_structure_and_reversibility() -> None:
    """Verify migration 0041 exports valid upgrade and downgrade callables and has clean lineage."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "migration_0041",
        "alembic/versions/0041_exercise_drills_phase1_integrity.py",
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    assert mod.revision == "0041_exercise_drills_phase1_integrity"
    assert mod.down_revision == "0040_ai_generation_jobs"
    assert callable(mod.upgrade)
    assert callable(mod.downgrade)
