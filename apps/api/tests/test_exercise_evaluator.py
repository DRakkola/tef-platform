"""Comprehensive test suite for TEF Exercise Drills — Phase 2:
- Pure deterministic evaluator unit tests (ExerciseEvaluator)
- Response-type dispatching and unsupported format rejection (fail-fast without side effects)
- Boundary condition validation (out-of-bounds, negative, non-int, ambiguous submissions)
- Option configuration validation (empty, no correct option, ambiguous multiple correct)
- Pedagogical feedback contract (distractor rationale for incorrect vs None for correct)
- Service integration: zero attempts, zero mistakes, zero evidence on rejected formats
- Answer-key and distractor-rationale confidentiality prior to submission
"""

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppException
from app.core.security import create_access_token, hash_password
from app.modules.assessments.models import Skill
from app.modules.exercises.evaluator import ExerciseEvaluationResult, ExerciseEvaluator
from app.modules.learning.enums import SkillCategory
from app.modules.learning.models import (
    Exercise,
    ExerciseAttempt,
    ExerciseSkill,
    Mistake,
    SkillAssessment,
    SkillEvidence,
)
from app.modules.learning.schemas import ExerciseAttemptRequest
from app.modules.users.models import User, UserRole

# ============================================================================
# 1. Unit Tests for Pure ExerciseEvaluator
# ============================================================================


def test_evaluator_single_choice_correct() -> None:
    """Correct single-choice submission yields full points, explanation, and no distractor rationale."""
    options = [
        {"content": "pomme", "is_correct": False, "distractor_rationale": "Fruit non approprié"},
        {"content": "livre", "is_correct": True, "explanation": "Bon choix d'objet d'étude"},
        {
            "content": "voiture",
            "is_correct": False,
            "distractor_rationale": "Moyen de transport hors-sujet",
        },
    ]
    req = ExerciseAttemptRequest(selected_option_index=1)

    result = ExerciseEvaluator.evaluate(
        response_type="single_choice",
        options_payload=options,
        points=10,
        explanation="Explication générale de la question.",
        req=req,
    )

    assert isinstance(result, ExerciseEvaluationResult)
    assert result.is_correct is True
    assert result.points_awarded == 10.0
    assert result.points_possible == 10.0
    assert result.user_response == "livre"
    assert result.correct_answer == "livre"
    assert result.explanation == "Explication générale de la question."
    assert result.distractor_rationale is None


def test_evaluator_single_choice_incorrect_with_rationale() -> None:
    """Incorrect submission returns 0 points, distractor rationale, and correct answer text."""
    options = [
        {
            "content": "pomme",
            "is_correct": False,
            "distractor_rationale": "Fruit non approprié ici.",
        },
        {"content": "livre", "is_correct": True},
        {"content": "voiture", "is_correct": False, "distractor_rationale": "Véhicule hors-sujet."},
    ]
    req = ExerciseAttemptRequest(selected_option_index=0)

    result = ExerciseEvaluator.evaluate(
        response_type="single_choice",
        options_payload=options,
        points=5,
        explanation="Le contexte demandait un livre.",
        req=req,
    )

    assert result.is_correct is False
    assert result.points_awarded == 0.0
    assert result.points_possible == 5.0
    assert result.user_response == "pomme"
    assert result.correct_answer == "livre"
    assert result.explanation == "Le contexte demandait un livre."
    assert result.distractor_rationale == "Fruit non approprié ici."


def test_evaluator_single_choice_incorrect_with_explanation_fallback() -> None:
    """Distractor using legacy 'explanation' key falls back cleanly to distractor_rationale."""
    options = [
        {"content": "Choix A", "is_correct": False, "explanation": "Piège grammatical fréquent."},
        {"content": "Choix B", "is_correct": True},
    ]
    req = ExerciseAttemptRequest(selected_option_index=0)

    result = ExerciseEvaluator.evaluate(
        response_type="single_choice",
        options_payload=options,
        points=5,
        explanation="Règle générale.",
        req=req,
    )

    assert result.is_correct is False
    assert result.distractor_rationale == "Piège grammatical fréquent."


def test_evaluator_single_choice_correct_never_returns_distractor_rationale() -> None:
    """A correct answer must never return distractor rationale, even if option contains explanation."""
    options = [
        {
            "content": "Choix A",
            "is_correct": True,
            "explanation": "Raison pour laquelle c'est correct",
        },
        {"content": "Choix B", "is_correct": False, "distractor_rationale": "Faux"},
    ]
    req = ExerciseAttemptRequest(selected_option_index=0)

    result = ExerciseEvaluator.evaluate(
        response_type="single_choice",
        options_payload=options,
        points=10,
        explanation="Explication générale.",
        req=req,
    )

    assert result.is_correct is True
    assert result.distractor_rationale is None


def test_evaluator_missing_or_invalid_option_index() -> None:
    """Missing, boolean, string, or non-int option index raises 422 INVALID_OPTION_INDEX."""
    options = [{"content": "A", "is_correct": True}, {"content": "B", "is_correct": False}]

    # None index
    with pytest.raises(AppException) as exc1:
        ExerciseEvaluator.evaluate(
            response_type="single_choice",
            options_payload=options,
            points=5,
            explanation=None,
            req=ExerciseAttemptRequest(selected_option_index=None),
        )
    assert exc1.value.status_code == 422
    assert exc1.value.code == "INVALID_OPTION_INDEX"

    # Out of bounds: negative
    with pytest.raises(AppException) as exc2:
        ExerciseEvaluator.evaluate(
            response_type="single_choice",
            options_payload=options,
            points=5,
            explanation=None,
            req=ExerciseAttemptRequest(selected_option_index=-1),
        )
    assert exc2.value.status_code == 422
    assert exc2.value.code == "INVALID_OPTION_INDEX"

    # Out of bounds: too high
    with pytest.raises(AppException) as exc3:
        ExerciseEvaluator.evaluate(
            response_type="single_choice",
            options_payload=options,
            points=5,
            explanation=None,
            req=ExerciseAttemptRequest(selected_option_index=2),
        )
    assert exc3.value.status_code == 422
    assert exc3.value.code == "INVALID_OPTION_INDEX"


def test_evaluator_ambiguous_submission() -> None:
    """Conflicting user_response and selected_option_index raises 422 AMBIGUOUS_SUBMISSION."""
    options = [
        {"content": "Option Alpha", "is_correct": True},
        {"content": "Option Beta", "is_correct": False},
    ]
    req = ExerciseAttemptRequest(selected_option_index=0, user_response="Option Beta")

    with pytest.raises(AppException) as exc:
        ExerciseEvaluator.evaluate(
            response_type="single_choice",
            options_payload=options,
            points=5,
            explanation=None,
            req=req,
        )
    assert exc.value.status_code == 422
    assert exc.value.code == "AMBIGUOUS_SUBMISSION"


def test_evaluator_invalid_exercise_configuration() -> None:
    """Empty options, missing correct option, or multiple correct options raise 500."""
    req = ExerciseAttemptRequest(selected_option_index=0)

    # Empty options
    with pytest.raises(AppException) as exc1:
        ExerciseEvaluator.evaluate(
            response_type="single_choice",
            options_payload=[],
            points=5,
            explanation=None,
            req=req,
        )
    assert exc1.value.status_code == 500
    assert exc1.value.code == "INVALID_EXERCISE_CONFIGURATION"

    # No correct answer
    with pytest.raises(AppException) as exc2:
        ExerciseEvaluator.evaluate(
            response_type="single_choice",
            options_payload=[
                {"content": "A", "is_correct": False},
                {"content": "B", "is_correct": False},
            ],
            points=5,
            explanation=None,
            req=req,
        )
    assert exc2.value.status_code == 500
    assert exc2.value.code == "INVALID_EXERCISE_CONFIGURATION"

    # Multiple correct answers in single choice
    with pytest.raises(AppException) as exc3:
        ExerciseEvaluator.evaluate(
            response_type="single_choice",
            options_payload=[
                {"content": "A", "is_correct": True},
                {"content": "B", "is_correct": True},
            ],
            points=5,
            explanation=None,
            req=req,
        )
    assert exc3.value.status_code == 500
    assert exc3.value.code == "INVALID_EXERCISE_CONFIGURATION"


@pytest.mark.parametrize(
    "unsupported_type",
    ["multiple_choice", "text_input", "gap_fill", "matching", "ordering", "unrecognized_format"],
)
def test_evaluator_unsupported_response_types(unsupported_type: str) -> None:
    """Unsupported response types raise 422 UNSUPPORTED_RESPONSE_TYPE without evaluating."""
    options = [{"content": "A", "is_correct": True}]
    req = ExerciseAttemptRequest(selected_option_index=0)

    with pytest.raises(AppException) as exc:
        ExerciseEvaluator.evaluate(
            response_type=unsupported_type,
            options_payload=options,
            points=5,
            explanation=None,
            req=req,
        )
    assert exc.value.status_code == 422
    assert exc.value.code == "UNSUPPORTED_RESPONSE_TYPE"


# ============================================================================
# 2. Service Integration Tests & Security Boundaries
# ============================================================================


@pytest.fixture
async def eval_student(db_session: AsyncSession) -> User:
    """Create a verified student user for evaluator testing."""
    student = User(
        email=f"eval_student_{uuid.uuid4().hex[:8]}@example.com",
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
def eval_student_headers(eval_student: User) -> dict[str, str]:
    token = create_access_token(eval_student.id, eval_student.role.value)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
async def single_choice_exercise_with_rationales(db_session: AsyncSession) -> Exercise:
    """Create a published single_choice exercise with rich distractor rationales."""
    skill = Skill(
        name="Conjugaison conditionnel",
        code=f"COND_{uuid.uuid4().hex[:6]}",
        category="grammar",
    )
    db_session.add(skill)
    await db_session.flush()

    exercise = Exercise(
        title="Si j'avais su (Conditionnel Passé)",
        prompt="Complétez la phrase avec la forme verbale correcte.",
        instructions="Choisissez une seule réponse.",
        category=SkillCategory.GRAMMAR,
        level="B2",
        difficulty=3,
        question_type="single_choice",
        response_type="single_choice",
        points=10,
        explanation="Avec 'si + plus-que-parfait', la principale requiert le conditionnel passé.",
        is_published=True,
        version=1,
        options_payload=[
            {
                "content": "je serais venu",
                "is_correct": True,
            },
            {
                "content": "je venais",
                "is_correct": False,
                "distractor_rationale": "L'imparfait n'exprime pas une conséquence d'une condition irréalisée dans le passé.",
            },
            {
                "content": "je viendrais",
                "is_correct": False,
                "distractor_rationale": "Le conditionnel présent correspond à une condition dans le présent ('si + imparfait').",
            },
        ],
    )
    db_session.add(exercise)
    await db_session.flush()

    ex_skill = ExerciseSkill(
        exercise_id=exercise.id,
        skill_id=skill.id,
        role="primary",
        weight=1.0,
    )
    db_session.add(ex_skill)
    await db_session.commit()
    await db_session.refresh(exercise)
    return exercise


@pytest.mark.asyncio
async def test_submit_single_choice_incorrect_returns_distractor_rationale(
    client: AsyncClient,
    eval_student: User,
    eval_student_headers: dict[str, str],
    single_choice_exercise_with_rationales: Exercise,
) -> None:
    """Submitting incorrect answer returns the specific distractor rationale and general explanation."""
    req_body = {
        "selected_option_index": 1,
        "idempotency_key": f"key_{uuid.uuid4().hex[:12]}",
    }
    resp = await client.post(
        f"/api/v1/exercises/{single_choice_exercise_with_rationales.id}/attempts",
        headers=eval_student_headers,
        json=req_body,
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["is_correct"] is False
    assert data["points_awarded"] == 0.0
    assert data["user_response"] == "je venais"
    assert data["correct_answer"] == "je serais venu"
    assert (
        data["distractor_rationale"]
        == "L'imparfait n'exprime pas une conséquence d'une condition irréalisée dans le passé."
    )
    assert "Avec 'si + plus-que-parfait'" in data["explanation"]


@pytest.mark.asyncio
async def test_submit_single_choice_correct_distractor_rationale_is_none(
    client: AsyncClient,
    eval_student: User,
    eval_student_headers: dict[str, str],
    single_choice_exercise_with_rationales: Exercise,
) -> None:
    """Submitting correct answer returns full points, explanation, and distractor_rationale=None."""
    req_body = {
        "selected_option_index": 0,
        "idempotency_key": f"key_{uuid.uuid4().hex[:12]}",
    }
    resp = await client.post(
        f"/api/v1/exercises/{single_choice_exercise_with_rationales.id}/attempts",
        headers=eval_student_headers,
        json=req_body,
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["is_correct"] is True
    assert data["points_awarded"] == 10.0
    assert data["user_response"] == "je serais venu"
    assert data["correct_answer"] == "je serais venu"
    assert data["distractor_rationale"] is None
    assert "Avec 'si + plus-que-parfait'" in data["explanation"]


@pytest.mark.asyncio
async def test_idempotent_duplicate_preserves_distractor_rationale(
    client: AsyncClient,
    eval_student: User,
    eval_student_headers: dict[str, str],
    single_choice_exercise_with_rationales: Exercise,
    db_session: AsyncSession,
) -> None:
    """Replayed idempotency key returns exact same attempt result with distractor_rationale."""
    idempotency_key = f"stable_key_{uuid.uuid4().hex[:12]}"
    req_body = {
        "selected_option_index": 2,
        "idempotency_key": idempotency_key,
    }

    # First attempt
    resp1 = await client.post(
        f"/api/v1/exercises/{single_choice_exercise_with_rationales.id}/attempts",
        headers=eval_student_headers,
        json=req_body,
    )
    assert resp1.status_code == 201
    data1 = resp1.json()
    assert (
        data1["distractor_rationale"]
        == "Le conditionnel présent correspond à une condition dans le présent ('si + imparfait')."
    )

    # Replayed attempt with same key
    resp2 = await client.post(
        f"/api/v1/exercises/{single_choice_exercise_with_rationales.id}/attempts",
        headers=eval_student_headers,
        json=req_body,
    )
    assert resp2.status_code == 201
    data2 = resp2.json()
    assert data2["id"] == data1["id"]
    assert data2["distractor_rationale"] == data1["distractor_rationale"]
    assert data2["points_awarded"] == data1["points_awarded"]

    # Verify no duplicate DB records
    attempts_count = await db_session.scalar(
        select(func.count(ExerciseAttempt.id)).where(
            ExerciseAttempt.user_id == eval_student.id,
            ExerciseAttempt.exercise_id == single_choice_exercise_with_rationales.id,
        )
    )
    assert attempts_count == 1


@pytest.mark.asyncio
async def test_unsupported_format_rejected_without_side_effects(
    client: AsyncClient,
    eval_student: User,
    eval_student_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """An exercise with unsupported response_type rejects submission with 422 and commits ZERO side effects."""
    skill = Skill(
        name="Compréhension Orale", code=f"CO_{uuid.uuid4().hex[:6]}", category="listening"
    )
    db_session.add(skill)
    await db_session.flush()

    unsupported_ex = Exercise(
        title="Exercice Texte Libre non supporté",
        prompt="Saisissez votre réponse.",
        category=SkillCategory.VOCABULARY,
        level="B1",
        difficulty=2,
        question_type="text_input",
        response_type="text_input",  # Unsupported in Phase 2
        points=5,
        is_published=True,
        options_payload=[{"content": "attendu", "is_correct": True}],
    )
    db_session.add(unsupported_ex)
    await db_session.flush()
    db_session.add(ExerciseSkill(exercise_id=unsupported_ex.id, skill_id=skill.id, role="primary"))
    await db_session.commit()

    req_body = {
        "selected_option_index": 0,
        "user_response": "attendu",
        "idempotency_key": f"key_{uuid.uuid4().hex[:12]}",
    }
    resp = await client.post(
        f"/api/v1/exercises/{unsupported_ex.id}/attempts",
        headers=eval_student_headers,
        json=req_body,
    )
    assert resp.status_code == 422
    err_body = resp.json()
    assert err_body["error"]["code"] == "UNSUPPORTED_RESPONSE_TYPE"

    # Strictly verify zero side-effect records were created
    attempts_count = await db_session.scalar(
        select(func.count(ExerciseAttempt.id)).where(
            ExerciseAttempt.exercise_id == unsupported_ex.id
        )
    )
    assert attempts_count == 0

    evidence_count = await db_session.scalar(
        select(func.count(SkillEvidence.id)).where(SkillEvidence.skill_id == skill.id)
    )
    assert evidence_count == 0

    assessment_count = await db_session.scalar(
        select(func.count(SkillAssessment.id)).where(SkillAssessment.skill_id == skill.id)
    )
    assert assessment_count == 0

    mistakes_count = await db_session.scalar(
        select(func.count(Mistake.id)).where(Mistake.exercise_id == unsupported_ex.id)
    )
    assert mistakes_count == 0


@pytest.mark.asyncio
async def test_pre_submission_practice_view_conceals_answer_keys_and_rationales(
    client: AsyncClient,
    eval_student_headers: dict[str, str],
    single_choice_exercise_with_rationales: Exercise,
) -> None:
    """Pre-submission practice endpoint strictly conceals correct answer flags and distractor rationales."""
    resp = await client.get(
        f"/api/v1/exercises/{single_choice_exercise_with_rationales.id}",
        headers=eval_student_headers,
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()

    # The exercise level must NOT leak explanation or answer key
    assert "explanation" not in data
    assert "correct_answer" not in data

    # Options must only contain content and order_index
    for opt in data["options"]:
        assert "content" in opt
        assert "order_index" in opt
        assert "is_correct" not in opt
        assert "distractor_rationale" not in opt
        assert "explanation" not in opt


@pytest.mark.asyncio
async def test_exercise_catalog_conceals_answer_keys_and_rationales(
    client: AsyncClient,
    eval_student_headers: dict[str, str],
    single_choice_exercise_with_rationales: Exercise,
) -> None:
    """List exercises catalog endpoint strictly conceals correct answers and explanations."""
    resp = await client.get(
        "/api/v1/exercises",
        headers=eval_student_headers,
    )
    assert resp.status_code == 200, resp.text
    exercises = resp.json()
    assert len(exercises) >= 1

    matched = next(
        (ex for ex in exercises if ex["id"] == str(single_choice_exercise_with_rationales.id)), None
    )
    assert matched is not None
    assert "explanation" not in matched
    assert "correct_answer" not in matched

    for opt in matched["options"]:
        assert "content" in opt
        assert "order_index" in opt
        assert "is_correct" not in opt
        assert "distractor_rationale" not in opt
        assert "explanation" not in opt
