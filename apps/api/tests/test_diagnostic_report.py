"""Report limits reflect evidence breadth rather than a single answer."""

import datetime
import uuid
from types import SimpleNamespace

import pytest

from app.modules.assessments.diagnostic_report import (
    build_diagnostic_report,
    frozen_result_question,
)
from app.modules.assessments.diagnostic_service import delivered_outcome, difficulty_to_logit
from app.modules.assessments.enums import AttemptStatus


@pytest.mark.parametrize(
    "documents,expected", [(1, "À confirmer par la pratique"), (2, "Signal préliminaire")]
)
def test_repeated_items_on_one_document_are_not_independent_skill_evidence(documents, expected):
    skill_id = uuid.uuid4()
    questions = []
    answers = {}
    for i in range(5):
        question_id = uuid.uuid4()
        questions.append(
            SimpleNamespace(
                id=question_id,
                skill_tags=[
                    SimpleNamespace(
                        skill_id=skill_id,
                        skill=SimpleNamespace(name="Délais"),
                        context={"evidence_type": "DIRECT"},
                    )
                ],
                stimulus=SimpleNamespace(content_text=f"Document {i % documents}"),
            )
        )
        answers[question_id] = SimpleNamespace(question_version=None)
    attempt = SimpleNamespace(
        status=AttemptStatus.SUBMITTED,
        submitted_at=datetime.datetime.now(datetime.UTC),
        assessment=SimpleNamespace(
            adaptive_config={"min_items": 5, "max_items": 8, "anchor_items": 2}
        ),
        score=SimpleNamespace(
            estimated_level="B1", skill_scores={str(skill_id): {"percentage": 20}}
        ),
    )
    report = build_diagnostic_report(attempt, questions, answers)
    assert report.assessed_skills[0].question_count == 5
    assert report.assessed_skills[0].independent_documents == documents
    assert report.assessed_skills[0].evidence_label == expected
    assert len(report.assessed_skills) == 1


@pytest.mark.parametrize(
    "level,phrase", [("A2", "niveaux inférieurs"), ("B2", "niveaux supérieurs")]
)
def test_boundary_estimates_state_the_unmeasured_range(level, phrase):
    attempt = SimpleNamespace(
        status=AttemptStatus.SUBMITTED,
        submitted_at=datetime.datetime.now(datetime.UTC),
        assessment=SimpleNamespace(
            adaptive_config={"min_items": 5, "max_items": 8, "anchor_items": 2}
        ),
        score=SimpleNamespace(estimated_level=level, skill_scores={}),
    )
    report = build_diagnostic_report(attempt, [], {uuid.uuid4(): object() for _ in range(5)})
    assert phrase in report.estimated_level_label
    assert report.unassessed_modalities == ["listening", "writing", "speaking"]


def test_corrections_keep_the_published_revision_after_an_editor_changes_the_question():
    question_id, skill_id, option_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    current = SimpleNamespace(id=question_id, prompt="Later revision", difficulty=5, level="B2")
    snapshot = {
        "prompt": "Delivered revision",
        "difficulty": 2,
        "level": "A2",
        "points": 1,
        "options": [{"id": str(option_id), "content": "Original answer", "is_correct": True}],
        "skill_tags": [{"skill_id": str(skill_id), "weight": 1.0}],
    }
    answer = SimpleNamespace(question_version=SimpleNamespace(snapshot_payload=snapshot))
    view = frozen_result_question(
        current, answer, {str(skill_id): SimpleNamespace(name="Original skill")}
    )
    assert view.prompt == "Delivered revision"
    assert view.level == "A2"
    assert view.options[0].content == "Original answer"
    assert view.options[0].is_correct is True
    assert view.skill_tags[0].skill.name == "Original skill"
    assert current.prompt == "Later revision"


def test_adaptation_keeps_the_delivered_difficulty_and_answer_key():
    option_id = uuid.uuid4()
    item = SimpleNamespace(
        selection_meta={"difficulty": 2, "correct_option_ids": [str(option_id)]},
        question=SimpleNamespace(difficulty=5, options=[]),
    )
    assert delivered_outcome(item, option_id) == (difficulty_to_logit(2), True)
