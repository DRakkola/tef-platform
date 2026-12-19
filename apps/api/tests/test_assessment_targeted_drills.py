"""Tests for Assessment Weaknesses to Targeted Exercise Drills flow:
- Preserving canonical skill_id in structured_weaknesses
- Linking published single_choice exercise drills to weaknesses
- Honest empty state when no matching drill exists (no silent substitution)
- Filtering out unpublished or non-single_choice exercises
- Preserving legacy weaknesses list for backward compatibility
"""

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.modules.admin.enums import SkillDimension, SkillTagRole
from app.modules.assessments.enums import (
    AssessmentType,
    QuestionType,
    ScoringPolicy,
)
from app.modules.assessments.models import (
    Assessment,
    AssessmentSection,
    AssessmentSectionQuestion,
    Question,
    QuestionOption,
    QuestionSkillTag,
    Skill,
)
from app.modules.learning.enums import SkillCategory
from app.modules.learning.models import Exercise, ExerciseSkill
from app.modules.users.models import User, UserRole


@pytest.fixture
async def drill_student(db_session: AsyncSession) -> User:
    """Create a verified test student."""
    user = User(
        email=f"drill_student_{uuid.uuid4().hex[:8]}@example.com",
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
def drill_student_headers(drill_student: User) -> dict[str, str]:
    token = create_access_token(drill_student.id, drill_student.role.value)
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_attempt_results_structured_weaknesses_links_published_drill(
    client: AsyncClient,
    db_session: AsyncSession,
    drill_student: User,
    drill_student_headers: dict[str, str],
) -> None:
    """Verify that an assessment attempt with an identified weakness links directly
    to a canonical published single_choice drill tagged with the same skill.
    """
    # 1. Create a canonical skill
    skill = Skill(
        code=f"skill_reading_{uuid.uuid4().hex[:6]}",
        name="Compréhension de l'écrit - Syntaxe",
        dimension=SkillDimension.LANGUAGE,
        domain="reading",
        category=SkillCategory.READING,
    )
    db_session.add(skill)
    await db_session.flush()

    # 2. Create an assessment with a question tagged to this skill
    assessment = Assessment(
        title="Test Évaluation Diagnostic",
        assessment_type=AssessmentType.READING,
        duration_seconds=1800,
        scoring_policy=ScoringPolicy.STANDARD_POINTS,
        pass_percentage=60.0,
        is_published=True,
    )
    db_session.add(assessment)
    await db_session.flush()

    section = AssessmentSection(
        assessment_id=assessment.id,
        title="Section Syntaxe",
        order_index=0,
    )
    db_session.add(section)
    await db_session.flush()

    q = Question(
        prompt="Quelle phrase est syntaxiquement correcte ?",
        points=1,
        question_type=QuestionType.SINGLE_CHOICE,
        status="published",
    )
    db_session.add(q)
    await db_session.flush()
    db_session.add(
        AssessmentSectionQuestion(assessment_section_id=section.id, question_id=q.id, order_index=0)
    )

    opt_correct = QuestionOption(
        question_id=q.id,
        content="Option Correcte",
        is_correct=True,
        order_index=0,
    )
    opt_wrong = QuestionOption(
        question_id=q.id,
        content="Option Incorrecte",
        is_correct=False,
        order_index=1,
    )
    db_session.add_all([opt_correct, opt_wrong])

    # Tag question to skill
    tag = QuestionSkillTag(
        question_id=q.id,
        skill_id=skill.id,
        role=SkillTagRole.PRIMARY,
        weight=1.0,
    )
    db_session.add(tag)
    await db_session.flush()

    # 3. Create a published single_choice drill tagged to this skill
    drill = Exercise(
        title="Drill Entraînement Syntaxe A1",
        prompt="Choisissez la bonne structure.",
        level="A1",
        difficulty=1,
        category=SkillCategory.READING,
        response_type="single_choice",
        is_published=True,
        options_payload=[
            {"text": "Réponse A", "is_correct": True, "rationale": "Parfait"},
            {"text": "Réponse B", "is_correct": False, "rationale": "Erreur d'accord"},
        ],
    )
    db_session.add(drill)
    await db_session.flush()

    ex_skill = ExerciseSkill(
        exercise_id=drill.id,
        skill_id=skill.id,
        weight=1.0,
    )
    db_session.add(ex_skill)
    await db_session.commit()

    # 4. Student starts attempt
    start_resp = await client.post(
        f"/api/v1/assessments/{assessment.id}/attempts",
        headers=drill_student_headers,
    )
    assert start_resp.status_code == 201
    attempt_id = start_resp.json()["id"]

    # 5. Answer question incorrectly to trigger weakness (< 70%)
    ans_resp = await client.post(
        f"/api/v1/attempts/{attempt_id}/answers",
        json={"question_id": str(q.id), "selected_option_id": str(opt_wrong.id)},
        headers=drill_student_headers,
    )
    assert ans_resp.status_code == 200

    # 6. Submit attempt
    sub_resp = await client.post(
        f"/api/v1/attempts/{attempt_id}/submit",
        headers=drill_student_headers,
    )
    assert sub_resp.status_code == 200
    results = sub_resp.json()

    # 7. Verify structured_weaknesses contains the canonical skill and drill
    assert "structured_weaknesses" in results
    assert len(results["structured_weaknesses"]) == 1

    weakness_item = results["structured_weaknesses"][0]
    assert weakness_item["skill_id"] == str(skill.id)
    assert weakness_item["skill_code"] == skill.code
    assert weakness_item["skill_name"] == skill.name
    assert weakness_item["score_percentage"] == 0.0
    assert weakness_item["exercise_id"] == str(drill.id)
    assert weakness_item["exercise_title"] == drill.title

    # 8. Verify legacy string array is preserved
    assert "weaknesses" in results
    assert len(results["weaknesses"]) == 1
    assert "Compréhension de l'écrit - Syntaxe (0%)" in results["weaknesses"][0]

    # 9. Verify GET /attempts/{id}/results also returns the same payload
    get_res = await client.get(
        f"/api/v1/attempts/{attempt_id}/results",
        headers=drill_student_headers,
    )
    assert get_res.status_code == 200
    get_data = get_res.json()
    assert len(get_data["structured_weaknesses"]) == 1
    assert get_data["structured_weaknesses"][0]["exercise_id"] == str(drill.id)


@pytest.mark.asyncio
async def test_attempt_results_structured_weakness_honest_empty_state(
    client: AsyncClient,
    db_session: AsyncSession,
    drill_student: User,
    drill_student_headers: dict[str, str],
) -> None:
    """Verify that when no drill exists for an identified weakness, exercise_id is None
    and NO silent substitution with an unrelated exercise occurs.
    """
    # 1. Create two separate skills
    skill_a = Skill(
        code=f"skill_weak_{uuid.uuid4().hex[:6]}",
        name="Compétence Sans Exercice",
        dimension=SkillDimension.LANGUAGE,
        domain="reading",
        category=SkillCategory.READING,
    )
    skill_b = Skill(
        code=f"skill_other_{uuid.uuid4().hex[:6]}",
        name="Autre Compétence",
        dimension=SkillDimension.LANGUAGE,
        domain="reading",
        category=SkillCategory.READING,
    )
    db_session.add_all([skill_a, skill_b])
    await db_session.flush()

    # 2. Create assessment with question tagged to skill_a
    assessment = Assessment(
        title="Test Sans Drill",
        assessment_type=AssessmentType.READING,
        duration_seconds=1800,
        scoring_policy=ScoringPolicy.STANDARD_POINTS,
        pass_percentage=60.0,
        is_published=True,
    )
    db_session.add(assessment)
    await db_session.flush()

    section = AssessmentSection(
        assessment_id=assessment.id,
        title="Section A",
        order_index=0,
    )
    db_session.add(section)
    await db_session.flush()

    q = Question(
        prompt="Question A",
        points=1,
        question_type=QuestionType.SINGLE_CHOICE,
        status="published",
    )
    db_session.add(q)
    await db_session.flush()
    db_session.add(
        AssessmentSectionQuestion(assessment_section_id=section.id, question_id=q.id, order_index=0)
    )

    opt_correct = QuestionOption(question_id=q.id, content="Bonne", is_correct=True, order_index=0)
    opt_wrong = QuestionOption(
        question_id=q.id, content="Mauvaise", is_correct=False, order_index=1
    )
    db_session.add_all([opt_correct, opt_wrong])

    tag = QuestionSkillTag(
        question_id=q.id,
        skill_id=skill_a.id,
        role=SkillTagRole.PRIMARY,
        weight=1.0,
    )
    db_session.add(tag)

    # 3. Create drill for skill_b ONLY (unrelated skill)
    drill_b = Exercise(
        title="Drill Pour Autre Compétence",
        prompt="Prompt B",
        level="A1",
        difficulty=1,
        category=SkillCategory.READING,
        response_type="single_choice",
        is_published=True,
        options_payload=[
            {"text": "A", "is_correct": True},
            {"text": "B", "is_correct": False},
        ],
    )
    db_session.add(drill_b)
    await db_session.flush()

    ex_skill_b = ExerciseSkill(
        exercise_id=drill_b.id,
        skill_id=skill_b.id,
        weight=1.0,
    )
    db_session.add(ex_skill_b)
    await db_session.commit()

    # 4. Take assessment, answer wrongly
    start_resp = await client.post(
        f"/api/v1/assessments/{assessment.id}/attempts",
        headers=drill_student_headers,
    )
    attempt_id = start_resp.json()["id"]

    await client.post(
        f"/api/v1/attempts/{attempt_id}/answers",
        json={"question_id": str(q.id), "selected_option_id": str(opt_wrong.id)},
        headers=drill_student_headers,
    )

    sub_resp = await client.post(
        f"/api/v1/attempts/{attempt_id}/submit",
        headers=drill_student_headers,
    )
    assert sub_resp.status_code == 200
    results = sub_resp.json()

    # 5. Verify honest empty state: exercise_id is None, NOT drill_b!
    assert len(results["structured_weaknesses"]) == 1
    weakness_item = results["structured_weaknesses"][0]
    assert weakness_item["skill_id"] == str(skill_a.id)
    assert weakness_item["exercise_id"] is None
    assert weakness_item["exercise_title"] is None


@pytest.mark.asyncio
async def test_attempt_results_filters_out_unsupported_or_unpublished_drills(
    client: AsyncClient,
    db_session: AsyncSession,
    drill_student: User,
    drill_student_headers: dict[str, str],
) -> None:
    """Verify that unpublished drills or drills with unsupported response types
    (e.g., multiple_choice) are NOT attached as playable drills.
    """
    skill = Skill(
        code=f"skill_filtering_{uuid.uuid4().hex[:6]}",
        name="Compétence Filtre Format",
        dimension=SkillDimension.LANGUAGE,
        domain="reading",
        category=SkillCategory.READING,
    )
    db_session.add(skill)
    await db_session.flush()

    assessment = Assessment(
        title="Test Filtres",
        assessment_type=AssessmentType.READING,
        duration_seconds=1800,
        scoring_policy=ScoringPolicy.STANDARD_POINTS,
        pass_percentage=60.0,
        is_published=True,
    )
    db_session.add(assessment)
    await db_session.flush()

    section = AssessmentSection(
        assessment_id=assessment.id,
        title="Sec",
        order_index=0,
    )
    db_session.add(section)
    await db_session.flush()

    q = Question(
        prompt="Question Filtre",
        points=1,
        question_type=QuestionType.SINGLE_CHOICE,
        status="published",
    )
    db_session.add(q)
    await db_session.flush()
    db_session.add(
        AssessmentSectionQuestion(assessment_section_id=section.id, question_id=q.id, order_index=0)
    )

    opt_correct = QuestionOption(question_id=q.id, content="Bonne", is_correct=True, order_index=0)
    opt_wrong = QuestionOption(
        question_id=q.id, content="Mauvaise", is_correct=False, order_index=1
    )
    db_session.add_all([opt_correct, opt_wrong])

    tag = QuestionSkillTag(
        question_id=q.id,
        skill_id=skill.id,
        role=SkillTagRole.PRIMARY,
        weight=1.0,
    )
    db_session.add(tag)

    # Drill 1: unpublished single_choice
    drill_unpub = Exercise(
        title="Drill Non Publié",
        prompt="Prompt",
        level="A1",
        difficulty=1,
        category=SkillCategory.READING,
        response_type="single_choice",
        is_published=False,  # Not published!
    )
    db_session.add(drill_unpub)
    await db_session.flush()
    db_session.add(ExerciseSkill(exercise_id=drill_unpub.id, skill_id=skill.id))

    # Drill 2: published multiple_choice (not supported for drills in Phase 3)
    drill_mc = Exercise(
        title="Drill Multiple Choice",
        prompt="Prompt",
        level="A1",
        difficulty=1,
        category=SkillCategory.READING,
        response_type="multiple_choice",  # Unsupported format!
        is_published=True,
    )
    db_session.add(drill_mc)
    await db_session.flush()
    db_session.add(ExerciseSkill(exercise_id=drill_mc.id, skill_id=skill.id))
    await db_session.commit()

    # Take assessment and fail
    start_resp = await client.post(
        f"/api/v1/assessments/{assessment.id}/attempts",
        headers=drill_student_headers,
    )
    attempt_id = start_resp.json()["id"]

    await client.post(
        f"/api/v1/attempts/{attempt_id}/answers",
        json={"question_id": str(q.id), "selected_option_id": str(opt_wrong.id)},
        headers=drill_student_headers,
    )

    sub_resp = await client.post(
        f"/api/v1/attempts/{attempt_id}/submit",
        headers=drill_student_headers,
    )
    assert sub_resp.status_code == 200
    results = sub_resp.json()

    # exercise_id must be None because neither candidate is a published single_choice
    assert len(results["structured_weaknesses"]) == 1
    weakness_item = results["structured_weaknesses"][0]
    assert weakness_item["exercise_id"] is None
