"""Deterministic evaluator for practice exercises."""

from typing import Any, ClassVar

from pydantic import BaseModel, ConfigDict

from app.core.exceptions import AppException
from app.modules.learning.schemas import ExerciseAttemptRequest


class ExerciseEvaluationResult(BaseModel):
    """Structured result of an exercise evaluation."""

    model_config = ConfigDict(frozen=True)

    is_correct: bool
    points_awarded: float
    points_possible: float
    user_response: str
    correct_answer: str
    explanation: str | None = None
    distractor_rationale: str | None = None
    feedback: dict[str, Any] | None = None


class ExerciseEvaluator:
    """Pure, deterministic evaluator supporting explicit response-type dispatch.

    Decouples grading logic and pedagogical feedback extraction from database
    operations, side-effect recording, and HTTP transport layers.
    """

    KNOWN_FUTURE_FORMATS: ClassVar[set[str]] = {
        "multiple_choice",
        "text_input",
        "gap_fill",
        "matching",
        "ordering",
    }

    @classmethod
    def evaluate(
        cls,
        response_type: str | None,
        options_payload: list[dict[str, Any]] | None,
        points: float,
        explanation: str | None,
        req: ExerciseAttemptRequest,
    ) -> ExerciseEvaluationResult:
        """Evaluate an exercise attempt deterministically based on response_type.

        Raises AppException on malformed submissions, invalid exercise configuration,
        or unsupported response types before any database transactions or learning-evidence
        side effects are performed.
        """
        r_type = (response_type or "single_choice").lower().strip()

        if r_type in cls.KNOWN_FUTURE_FORMATS:
            raise AppException(
                status_code=422,
                code="UNSUPPORTED_RESPONSE_TYPE",
                message=f"Response type '{response_type}' is not supported in this evaluation phase",
            )

        if r_type == "single_choice":
            return cls._evaluate_single_choice(
                options_payload=options_payload,
                points=points,
                explanation=explanation,
                req=req,
            )

        raise AppException(
            status_code=422,
            code="UNSUPPORTED_RESPONSE_TYPE",
            message=f"Unknown or unsupported response type '{response_type}'",
        )

    @classmethod
    def _evaluate_single_choice(
        cls,
        options_payload: list[dict[str, Any]] | None,
        points: float,
        explanation: str | None,
        req: ExerciseAttemptRequest,
    ) -> ExerciseEvaluationResult:
        """Evaluate single-choice submission against authoritative options payload."""
        if not options_payload or not isinstance(options_payload, list):
            raise AppException(
                status_code=500,
                code="INVALID_EXERCISE_CONFIGURATION",
                message="Exercise options configuration is missing or invalid",
            )

        for opt in options_payload:
            if not isinstance(opt, dict):
                raise AppException(
                    status_code=500,
                    code="INVALID_EXERCISE_CONFIGURATION",
                    message="Exercise options contain invalid option objects",
                )

        correct_options = [opt for opt in options_payload if opt.get("is_correct") is True]
        if not correct_options:
            raise AppException(
                status_code=500,
                code="INVALID_EXERCISE_CONFIGURATION",
                message="Exercise options configuration is missing a correct answer",
            )
        if len(correct_options) > 1:
            raise AppException(
                status_code=500,
                code="INVALID_EXERCISE_CONFIGURATION",
                message="Exercise configuration is ambiguous: multiple correct answers configured for single_choice",
            )

        idx = req.selected_option_index
        if idx is None:
            raise AppException(
                status_code=422,
                code="INVALID_OPTION_INDEX",
                message="selected_option_index is required for single_choice evaluation",
            )
        if isinstance(idx, bool) or not isinstance(idx, int):
            raise AppException(
                status_code=422,
                code="INVALID_OPTION_INDEX",
                message="selected_option_index must be an integer",
            )
        if idx < 0 or idx >= len(options_payload):
            raise AppException(
                status_code=422,
                code="INVALID_OPTION_INDEX",
                message=f"selected_option_index {idx} is out of bounds (valid range: 0-{len(options_payload) - 1})",
            )

        selected_opt = options_payload[idx]
        user_response_str = str(selected_opt.get("content", ""))

        # Ambiguous submission validation: if user_response is provided and non-empty,
        # it must match the option content at selected_option_index.
        if (
            req.user_response is not None
            and req.user_response.strip() != ""
            and req.user_response.strip() != user_response_str.strip()
        ):
            raise AppException(
                status_code=422,
                code="AMBIGUOUS_SUBMISSION",
                message="Submitted user_response conflicts with selected_option_index content",
            )

        is_correct = bool(selected_opt.get("is_correct"))
        pts_awarded = float(points) if is_correct else 0.0
        pts_possible = float(points)

        distractor_rationale = None
        if not is_correct:
            distractor_rationale = selected_opt.get("distractor_rationale") or selected_opt.get(
                "explanation"
            )

        return ExerciseEvaluationResult(
            is_correct=is_correct,
            points_awarded=pts_awarded,
            points_possible=pts_possible,
            user_response=user_response_str,
            correct_answer=str(correct_options[0].get("content", "")),
            explanation=explanation,
            distractor_rationale=distractor_rationale,
        )
