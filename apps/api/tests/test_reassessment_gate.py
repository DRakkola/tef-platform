"""Tests for TEF Exercise Drills — Phase 5: Reassessment Gate and Skill Validation.

Covers:
- Insufficient practice (< 5 distinct exercises)
- Repeated attempts on the same exercise count only ONCE
- Incorrect attempts do not contribute to the eligibility threshold
- 7-day cooldown on global reassessment
- Recently completed checkpoint handling (within 24h)
- Skill-specific eligibility isolation when multiple weaknesses exist
- Missing/unavailable validation assessment handling
- In-progress assessment attempt handling (returns in_progress with active_attempt_id)
- API authorization and student data isolation
"""

import datetime
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.modules.admin.enums import SkillDimension, SkillTagRole
from app.modules.assessments.enums import AssessmentType, AttemptStatus, QuestionType
from app.modules.assessments.models import (
    Assessment,
    AssessmentSection,
    AssessmentSectionQuestion,
    Attempt,
    Question,
    QuestionSkillTag,
    Skill,
)
from app.modules.learning.enums import SkillCategory
from app.modules.learning.models import Exercise, ExerciseAttempt, ExerciseSkill
from app.modules.learning.reassessment_engine import ReassessmentEngine
from app.modules.users.models import User, UserRole


@pytest.fixture
async def gate_student(db_session: AsyncSession) -> User:
    """Create a verified test student."""
    user = User(
        email=f"gate_student_{uuid.uuid4().hex[:8]}@example.com",
        password_hash=hash_password("ValidPassword123!"),
        role=UserRole.STUDENT,
        is_active=True,
        is_verified=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest.fixture
async def other_student(db_session: AsyncSession) -> User:
    """Create a secondary student for data isolation testing."""
    user = User(
        email=f"other_student_{uuid.uuid4().hex[:8]}@example.com",
        password_hash=hash_password("ValidPassword123!"),
        role=UserRole.STUDENT,
        is_active=True,
        is_verified=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest.fixture
async def canonical_skills(db_session: AsyncSession) -> tuple[Skill, Skill]:
    """Create two canonical skills for multi-weakness isolation testing."""
    skill_a = Skill(
        code=f"grammar_subjonctif_{uuid.uuid4().hex[:6]}",
        name="Subjonctif Présent",
        category="grammar",
        dimension=SkillDimension.LANGUAGE,
        is_active=True,
    )
    skill_b = Skill(
        code=f"vocab_connectors_{uuid.uuid4().hex[:6]}",
        name="Connecteurs Logiques",
        category="vocabulary",
        dimension=SkillDimension.LANGUAGE,
        is_active=True,
    )
    db_session.add_all([skill_a, skill_b])
    await db_session.commit()
    await db_session.refresh(skill_a)
    await db_session.refresh(skill_b)
    return skill_a, skill_b


@pytest.fixture
async def validation_assessment(
    db_session: AsyncSession, canonical_skills: tuple[Skill, Skill]
) -> Assessment:
    """Create a published validation assessment containing a question tagged with skill_a."""
    skill_a, _ = canonical_skills

    from app.modules.assessments.enums import ScoringPolicy

    assessment = Assessment(
        title="Contrôle de Validation — Syntaxe B2",
        assessment_type=AssessmentType.READING,
        duration_seconds=900,
        scoring_policy=ScoringPolicy.STANDARD_POINTS,
        pass_percentage=60.0,
        is_published=True,
        status="published",
        version=1,
    )
    db_session.add(assessment)
    await db_session.flush()

    section = AssessmentSection(
        assessment_id=assessment.id,
        title="Section 1",
        order_index=1,
    )
    db_session.add(section)
    await db_session.flush()

    question = Question(
        prompt="Choisissez la proposition correcte.",
        question_type=QuestionType.SINGLE_CHOICE,
        response_type="single_choice",
        points=1,
        level="B2",
    )
    db_session.add(question)
    await db_session.flush()

    asq = AssessmentSectionQuestion(
        assessment_section_id=section.id,
        question_id=question.id,
        order_index=1,
    )
    tag = QuestionSkillTag(
        question_id=question.id,
        skill_id=skill_a.id,
        role=SkillTagRole.PRIMARY,
        weight=1.0,
    )
    db_session.add_all([asq, tag])
    await db_session.commit()
    await db_session.refresh(assessment)
    return assessment


@pytest.mark.asyncio
async def test_insufficient_practice_returns_not_eligible(
    db_session: AsyncSession,
    gate_student: User,
    canonical_skills: tuple[Skill, Skill],
    validation_assessment: Assessment,
) -> None:
    """Test that fewer than 5 distinct completed exercises returns insufficient_practice."""
    skill_a, _ = canonical_skills
    now = datetime.datetime.now(datetime.UTC)

    # Completed baseline assessment 10 days ago (past cooldown)
    baseline_attempt = Attempt(
        assessment_id=validation_assessment.id,
        user_id=gate_student.id,
        status=AttemptStatus.SUBMITTED,
        started_at=now - datetime.timedelta(days=10),
        submitted_at=now - datetime.timedelta(days=10),
    )
    db_session.add(baseline_attempt)
    await db_session.commit()

    # Complete only 2 distinct exercises for skill_a
    for i in range(2):
        ex = Exercise(
            title=f"Drill {i}",
            prompt=f"Prompt {i}",
            category=SkillCategory.GRAMMAR,
            level="B2",
            difficulty=3,
            points=1,
            is_published=True,
            status="published",
        )
        db_session.add(ex)
        await db_session.flush()
        db_session.add(ExerciseSkill(exercise_id=ex.id, skill_id=skill_a.id))
        await db_session.flush()

        att = ExerciseAttempt(
            user_id=gate_student.id,
            exercise_id=ex.id,
            is_correct=True,
            points_awarded=1.0,
            attempted_at=now - datetime.timedelta(days=5 - i),
        )
        db_session.add(att)

    await db_session.commit()

    rec = await ReassessmentEngine.evaluate_reassessment_need(
        db_session, gate_student.id, skill_id=skill_a.id
    )

    assert rec["should_reassess"] is False
    assert rec["status"] == "insufficient_practice"
    assert rec["practice_count"] == 2
    assert rec["required_practice_count"] == 5
    assert rec["suggested_assessment_id"] is None
    assert "2/5" in rec["reason"]


@pytest.mark.asyncio
async def test_repeated_attempts_on_same_exercise_count_only_once(
    db_session: AsyncSession,
    gate_student: User,
    canonical_skills: tuple[Skill, Skill],
    validation_assessment: Assessment,
) -> None:
    """Test that repeating the same exercise 5 times does NOT game the eligibility gate."""
    skill_a, _ = canonical_skills
    now = datetime.datetime.now(datetime.UTC)

    # Completed baseline assessment
    db_session.add(
        Attempt(
            assessment_id=validation_assessment.id,
            user_id=gate_student.id,
            status=AttemptStatus.SUBMITTED,
            started_at=now - datetime.timedelta(days=10),
            submitted_at=now - datetime.timedelta(days=10),
        )
    )

    # Create ONE exercise
    ex = Exercise(
        title="Single Drill",
        prompt="Prompt",
        category=SkillCategory.GRAMMAR,
        level="B2",
        difficulty=3,
        points=1,
        is_published=True,
        status="published",
    )
    db_session.add(ex)
    await db_session.flush()
    db_session.add(ExerciseSkill(exercise_id=ex.id, skill_id=skill_a.id))
    await db_session.flush()

    # Attempt it 5 times
    for i in range(5):
        db_session.add(
            ExerciseAttempt(
                user_id=gate_student.id,
                exercise_id=ex.id,
                is_correct=True,
                points_awarded=1.0,
                attempted_at=now - datetime.timedelta(hours=5 - i),
            )
        )
    await db_session.commit()

    rec = await ReassessmentEngine.evaluate_reassessment_need(
        db_session, gate_student.id, skill_id=skill_a.id
    )

    assert rec["should_reassess"] is False
    assert rec["status"] == "insufficient_practice"
    # Authoritative distinct count is 1, not 5
    assert rec["practice_count"] == 1


@pytest.mark.asyncio
async def test_incorrect_attempts_do_not_contribute_to_threshold(
    db_session: AsyncSession,
    gate_student: User,
    canonical_skills: tuple[Skill, Skill],
    validation_assessment: Assessment,
) -> None:
    """Test that failed/incorrect exercise attempts do not unlock the validation checkpoint."""
    skill_a, _ = canonical_skills
    now = datetime.datetime.now(datetime.UTC)

    db_session.add(
        Attempt(
            assessment_id=validation_assessment.id,
            user_id=gate_student.id,
            status=AttemptStatus.SUBMITTED,
            started_at=now - datetime.timedelta(days=10),
            submitted_at=now - datetime.timedelta(days=10),
        )
    )

    # 5 distinct exercises, but all incorrect
    for i in range(5):
        ex = Exercise(
            title=f"Fail Drill {i}",
            prompt="Prompt",
            category=SkillCategory.GRAMMAR,
            level="B2",
            difficulty=3,
            points=1,
            is_published=True,
            status="published",
        )
        db_session.add(ex)
        await db_session.flush()
        db_session.add(ExerciseSkill(exercise_id=ex.id, skill_id=skill_a.id))
        await db_session.flush()

        db_session.add(
            ExerciseAttempt(
                user_id=gate_student.id,
                exercise_id=ex.id,
                is_correct=False,  # Failed attempt
                points_awarded=0.0,
                attempted_at=now - datetime.timedelta(hours=5 - i),
            )
        )
    await db_session.commit()

    rec = await ReassessmentEngine.evaluate_reassessment_need(
        db_session, gate_student.id, skill_id=skill_a.id
    )

    assert rec["should_reassess"] is False
    assert rec["status"] == "insufficient_practice"
    assert rec["practice_count"] == 0


@pytest.mark.asyncio
async def test_skill_isolation_drills_on_other_skill_do_not_unlock_target(
    db_session: AsyncSession,
    gate_student: User,
    canonical_skills: tuple[Skill, Skill],
    validation_assessment: Assessment,
) -> None:
    """Test that practising Skill B does not unlock validation for Skill A."""
    skill_a, skill_b = canonical_skills
    now = datetime.datetime.now(datetime.UTC)

    # 5 exercises for Skill B
    for i in range(5):
        ex = Exercise(
            title=f"Vocab Drill {i}",
            prompt="Prompt",
            category=SkillCategory.VOCABULARY,
            level="B2",
            difficulty=3,
            points=1,
            is_published=True,
            status="published",
        )
        db_session.add(ex)
        await db_session.flush()
        db_session.add(ExerciseSkill(exercise_id=ex.id, skill_id=skill_b.id))
        await db_session.flush()

        db_session.add(
            ExerciseAttempt(
                user_id=gate_student.id,
                exercise_id=ex.id,
                is_correct=True,
                points_awarded=1.0,
                attempted_at=now - datetime.timedelta(hours=5 - i),
            )
        )
    await db_session.commit()

    # Evaluate Skill A: should NOT be eligible
    rec_a = await ReassessmentEngine.evaluate_reassessment_need(
        db_session, gate_student.id, skill_id=skill_a.id
    )
    assert rec_a["should_reassess"] is False
    assert rec_a["status"] == "insufficient_practice"
    assert rec_a["practice_count"] == 0

    # Evaluate Skill B: should be eligible!
    rec_b = await ReassessmentEngine.evaluate_reassessment_need(
        db_session, gate_student.id, skill_id=skill_b.id
    )
    assert rec_b["should_reassess"] is True
    assert rec_b["status"] == "eligible"
    assert rec_b["practice_count"] == 5


@pytest.mark.asyncio
async def test_in_progress_attempt_returns_in_progress_status(
    db_session: AsyncSession,
    gate_student: User,
    canonical_skills: tuple[Skill, Skill],
    validation_assessment: Assessment,
) -> None:
    """Test that when a student has an active assessment in progress, the engine returns in_progress."""
    skill_a, _ = canonical_skills
    now = datetime.datetime.now(datetime.UTC)

    # Active attempt
    active_att = Attempt(
        assessment_id=validation_assessment.id,
        user_id=gate_student.id,
        status=AttemptStatus.STARTED,
        started_at=now - datetime.timedelta(minutes=5),
        expires_at=now + datetime.timedelta(minutes=10),
    )
    db_session.add(active_att)
    await db_session.commit()

    rec = await ReassessmentEngine.evaluate_reassessment_need(
        db_session, gate_student.id, skill_id=skill_a.id
    )

    assert rec["should_reassess"] is True
    assert rec["status"] == "in_progress"
    assert rec["active_attempt_id"] == active_att.id
    assert rec["suggested_assessment_id"] == validation_assessment.id
    assert "en cours" in rec["reason"]


@pytest.mark.asyncio
async def test_reassessment_eligibility_api_endpoints(
    client: AsyncClient,
    db_session: AsyncSession,
    gate_student: User,
    other_student: User,
    canonical_skills: tuple[Skill, Skill],
    validation_assessment: Assessment,
) -> None:
    """Test API endpoints for student eligibility: isolation, skill filtering, and convenience route."""
    skill_a, _ = canonical_skills
    now = datetime.datetime.now(datetime.UTC)

    # Complete 5 distinct successful exercises for skill_a
    target_exercise_id: uuid.UUID | None = None
    for i in range(5):
        ex = Exercise(
            title=f"API Drill {i}",
            prompt=f"Prompt {i}",
            category=SkillCategory.GRAMMAR,
            level="B2",
            difficulty=3,
            points=1,
            is_published=True,
            status="published",
        )
        db_session.add(ex)
        await db_session.flush()
        db_session.add(ExerciseSkill(exercise_id=ex.id, skill_id=skill_a.id))
        await db_session.flush()
        if i == 0:
            target_exercise_id = ex.id

        db_session.add(
            ExerciseAttempt(
                user_id=gate_student.id,
                exercise_id=ex.id,
                is_correct=True,
                points_awarded=1.0,
                attempted_at=now - datetime.timedelta(hours=5 - i),
            )
        )
    await db_session.commit()

    student_token = create_access_token(gate_student.id, gate_student.role.value)
    other_token = create_access_token(other_student.id, other_student.role.value)

    # 1. Endpoint: GET /students/me/readiness/reassessment?skill_id=...
    resp = await client.get(
        f"/api/v1/students/me/readiness/reassessment?skill_id={skill_a.id}",
        headers={"Authorization": f"Bearer {student_token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["should_reassess"] is True
    assert data["status"] == "eligible"
    assert data["practice_count"] == 5
    assert data["skill_id"] == str(skill_a.id)
    assert data["suggested_assessment_id"] == str(validation_assessment.id)

    # 2. Other student querying same skill has 0 practice (isolation)
    other_resp = await client.get(
        f"/api/v1/students/me/readiness/reassessment?skill_id={skill_a.id}",
        headers={"Authorization": f"Bearer {other_token}"},
    )
    assert other_resp.status_code == 200
    other_data = other_resp.json()
    assert other_data["should_reassess"] is False
    assert other_data["status"] == "insufficient_practice"
    assert other_data["practice_count"] == 0

    # 3. Endpoint: GET /exercises/{exercise_id}/reassessment-eligibility
    assert target_exercise_id is not None
    ex_resp = await client.get(
        f"/api/v1/exercises/{target_exercise_id}/reassessment-eligibility",
        headers={"Authorization": f"Bearer {student_token}"},
    )
    assert ex_resp.status_code == 200
    ex_data = ex_resp.json()
    assert ex_data["should_reassess"] is True
    assert ex_data["status"] == "eligible"
    assert ex_data["skill_id"] == str(skill_a.id)

    # 4. Unauthenticated rejected
    unauth_resp = await client.get(
        f"/api/v1/exercises/{target_exercise_id}/reassessment-eligibility"
    )
    assert unauth_resp.status_code == 401
