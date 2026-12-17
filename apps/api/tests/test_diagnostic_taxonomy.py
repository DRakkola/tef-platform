"""Diagnostic targets, explicit weighting, immutable attribution and evidence independence."""

import datetime
import json
import uuid
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select

from app.modules.admin.diagnostic_proposals import build_reading_proposal
from app.modules.admin.diagnostic_tagging import audit_diagnostic_tags
from app.modules.admin.diagnostic_taxonomy import (
    VERSION_ID,
    WEIGHTING_MODEL,
    build_diagnostic_catalog,
)
from app.modules.admin.enums import SkillDimension, TaxonomyLifecycleStatus
from app.modules.admin.models import QuestionVersion, TaxonomyVersion
from app.modules.admin.reading_diagnostic_mapping import proposed_targets
from app.modules.admin.reading_taxonomy_data import seed_reading_taxonomy
from app.modules.admin.tagging_service import TaggingValidationEngine
from app.modules.admin.taxonomy_seeder import TaxonomySeeder, TaxonomyValidationError
from app.modules.assessments.enums import ScoringPolicy
from app.modules.assessments.models import (
    AttemptAnswer,
    Question,
    QuestionOption,
    QuestionSkillTag,
    Skill,
)
from app.modules.assessments.scoring import ScoringEngine
from app.modules.learning.readiness_engine import ReadinessEngine
from app.modules.learning.readiness_models import SkillEvidence


def context(kind="DIRECT"):
    return {
        "weighting_model": WEIGHTING_MODEL,
        "evidence_type": kind,
        "rationale": "Le contraste des réponses exige la compétence indiquée.",
        "basis": "REVIEWED",
    }


async def stage(db, tmp_path):
    import yaml

    path = tmp_path / "diagnostic.yaml"
    path.write_text(
        yaml.safe_dump(build_diagnostic_catalog(), allow_unicode=True), encoding="utf-8"
    )
    await TaxonomySeeder.seed(db, path)


def test_diagnostic_catalog_is_a_clean_three_level_training_tree():
    catalog = build_diagnostic_catalog()
    by_code = {s["code"]: s for s in catalog["skills"]}
    assert len(by_code) == len(catalog["skills"])
    assert catalog["taxonomy_version"]["status"] == "draft"
    assert sum(s["assessable"] for s in by_code.values()) == 174
    assert {m["code"] for m in catalog["modalities"]} == {
        "reading",
        "listening",
        "writing",
        "speaking",
    }
    for skill in by_code.values():
        if skill["assessable"]:
            assert skill["parent_code"]
            assert not by_code[skill["parent_code"]]["assessable"]
            assert skill["diagnostic_profile"]["practice_focus"]
            assert not any(s.get("parent_code") == skill["code"] for s in by_code.values())
    assert "reasoning_reading_root" not in by_code
    assert by_code["pronoun_usage.direct_object"]["parent_code"] == "pronoun_usage"
    catalog["skills"].clear()
    assert build_diagnostic_catalog()["skills"]  # callers cannot corrupt cached release data


@pytest.mark.asyncio
async def test_staging_draft_never_reactivates_or_contaminates_active_release(db_session, tmp_path):
    await TaxonomySeeder.seed(db_session)
    before = await db_session.scalar(select(func.count(Skill.id)))
    await seed_reading_taxonomy(db_session)
    assert await db_session.scalar(select(func.count(Skill.id))) == before
    await stage(db_session, tmp_path)
    active = await db_session.scalar(
        select(TaxonomyVersion).where(TaxonomyVersion.status == TaxonomyLifecycleStatus.ACTIVE)
    )
    draft = await db_session.get(TaxonomyVersion, uuid.UUID(VERSION_ID))
    assert active.version == "v1" and draft.status == TaxonomyLifecycleStatus.DRAFT
    assert draft.activated_at is None
    first_count = await db_session.scalar(select(func.count(Skill.id)))
    await stage(db_session, tmp_path)
    assert await db_session.scalar(select(func.count(Skill.id))) == first_count
    draft.status = TaxonomyLifecycleStatus.ACTIVE
    active.status = TaxonomyLifecycleStatus.ARCHIVED
    await db_session.commit()
    with pytest.raises(TaxonomyValidationError):
        await stage(db_session, tmp_path)


@pytest.mark.asyncio
async def test_global_weights_accept_mixed_dimensions_but_reject_families_and_mixed_modes(
    db_session,
):
    version = TaxonomyVersion(version="diag-test", name="Test", status="active")
    db_session.add(version)
    await db_session.flush()
    parent = Skill(
        code="family",
        name="Family",
        dimension=SkillDimension.REASONING,
        taxonomy_version_id=version.id,
        is_assessable=False,
    )
    db_session.add(parent)
    await db_session.flush()
    first = Skill(
        code="operation",
        name="Operation",
        dimension=SkillDimension.REASONING,
        taxonomy_version_id=version.id,
        parent_id=parent.id,
        is_assessable=True,
    )
    second = Skill(
        code="language",
        name="Language",
        dimension=SkillDimension.LANGUAGE,
        taxonomy_version_id=version.id,
        is_assessable=True,
    )
    db_session.add_all([first, second])
    await db_session.flush()
    tags = [
        {"skill_id": first.id, "weight": 0.8, "role": "primary", "context": context()},
        {
            "skill_id": second.id,
            "weight": 0.2,
            "role": "secondary",
            "context": context("SUPPORTING"),
        },
    ]
    _, issues = await TaggingValidationEngine.audit_skill_tags(db_session, tags)
    assert not issues
    assert (
        await audit_diagnostic_tags(
            db_session, [{**tags[0], "skill_id": parent.id, "weight": 1}], [parent]
        )
    )[0]["code"] == "DIAGNOSTIC_LEAF_REQUIRED"
    _, issues = await TaggingValidationEngine.audit_skill_tags(
        db_session, [tags[0], {**tags[1], "context": None}]
    )
    assert "MIXED_WEIGHTING_MODELS" in {i["code"] for i in issues}
    _, issues = await TaggingValidationEngine.audit_skill_tags(
        db_session, [{**tags[0], "weight": float("nan")}, tags[1]]
    )
    assert "INVALID_TAG_WEIGHT" in {i["code"] for i in issues}
    _, issues = await TaggingValidationEngine.audit_skill_tags(
        db_session, [{**tags[0], "role": "secondary"}, tags[1]]
    )
    assert "DIAGNOSTIC_PRIMARY_COUNT" in {i["code"] for i in issues}


def test_scoring_uses_delivered_skill_weights_and_points_after_working_question_retag():
    qid, old_skill, new_skill, option_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    question = Question(
        id=qid,
        prompt="Changed",
        points=99,
        question_type="single_choice",
        response_type="single_choice",
    )
    question.options = [
        QuestionOption(id=option_id, content="Correct", is_correct=True, order_index=0)
    ]
    question.skill_tags = [QuestionSkillTag(skill_id=new_skill, weight=1, role="primary")]
    version = QuestionVersion(
        question_id=qid,
        version=1,
        snapshot_payload={
            "points": 2,
            "response_type": "single_choice",
            "options": [
                {"id": str(option_id), "content": "Original", "is_correct": True, "order_index": 0}
            ],
            "skill_tags": [
                {"skill_id": str(old_skill), "role": "primary", "weight": 1, "context": context()}
            ],
        },
    )
    answer = AttemptAnswer(question_id=qid, selected_option_id=option_id, question_version=version)
    assessment = SimpleNamespace(
        sections=[SimpleNamespace(questions=[question])],
        scoring_policy=ScoringPolicy.STANDARD_POINTS,
        pass_percentage=None,
    )
    result = ScoringEngine.calculate_score(assessment, [answer])
    assert result.max_points == 2 and result.total_points == 2
    assert str(old_skill) in result.skill_scores and str(new_skill) not in result.skill_scores
    assert result.skill_scores[str(old_skill)]["max"] == 2


def evidence(cluster, score=100, weight=0.8):
    return SkillEvidence(
        source_type="assessment_item",
        source_id=uuid.uuid4(),
        normalized_score=score,
        raw_score=score / 100,
        weight=weight,
        confidence=0.85,
        observed_at=datetime.datetime.now(datetime.UTC),
        metadata_payload={"weighting_model": WEIGHTING_MODEL, "document_cluster": cluster},
    )


def test_retakes_and_grouped_questions_do_not_multiply_diagnostic_confidence():
    result = ReadinessEngine.calculate_skill_estimate([evidence("same") for _ in range(20)])
    assert result["observation_count"] == 1
    assert result["diagnostic_effective_exposure"] == 0.8
    assert result["insufficient_data"] and result["estimated_level"] is None
    diverse = ReadinessEngine.calculate_skill_estimate([evidence(str(i)) for i in range(3)])
    assert not diverse["insufficient_data"] and diverse["observation_count"] == 3
    supporting = ReadinessEngine.calculate_skill_estimate(
        [evidence(str(i), weight=0.1) for i in range(3)]
    )
    assert supporting["insufficient_data"] and supporting["confidence"] < 0.25


def test_repeated_failure_on_one_document_does_not_dominate_other_documents():
    result = ReadinessEngine.calculate_skill_estimate(
        [*[evidence("A", 0) for _ in range(20)], evidence("B", 100), evidence("C", 100)]
    )
    assert result["estimate"] == pytest.approx(66.7, abs=0.1)
    assert result["observation_count"] == 3


@pytest.mark.asyncio
async def test_leaf_picker_is_versioned_paginated_and_admin_only(
    client, db_session, tmp_path, admin_auth_headers, student_auth_headers, teacher_auth_headers
):
    await TaxonomySeeder.seed(db_session)
    await stage(db_session, tmp_path)
    url = f"/api/v1/admin/taxonomy/tagging-catalog?version_id={VERSION_ID}&modality=reading&page_size=3"
    response = await client.get(url, headers=admin_auth_headers)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["total"] > 100 and len(data["items"]) == 3
    assert all(len(s["path"]) == 3 and s["practice_focus"] for s in data["items"])
    assert data["taxonomy_version_id"] == VERSION_ID
    assert (await client.get(url, headers=student_auth_headers)).status_code == 403
    assert (await client.get(url, headers=teacher_auth_headers)).status_code == 403
    assert (await client.get(url)).status_code == 401
    assert (await client.get(url + "&page_size=101", headers=admin_auth_headers)).status_code == 422
    current = await client.get("/api/v1/admin/taxonomy/tagging-catalog", headers=admin_auth_headers)
    assert current.json()["taxonomy_version_id"] != VERSION_ID


def test_every_source_item_has_a_fingerprinted_draft_and_valid_granular_targets():
    mapping = proposed_targets()
    assert len(mapping) == 214
    source = {
        "id": "DOC:TEST",
        "revision": 1,
        "blocks": [],
        "student_presentation": {"markdown": "Document source"},
    }
    questions = [
        {
            "id": qid,
            "revision": 3,
            "targets": [{"stimulus": {"id": source["id"], "revision": 1}}],
            "metadata": {"skill_tags": []},
            "prompt": [],
            "options": [],
            "answer_key": None,
            "feedback": {"explanation": None},
        }
        for qid in mapping
    ]
    bank = {"export_id": "synthetic-review", "questions": questions, "stimuli": [source]}
    result = build_reading_proposal(bank)
    assert result["summary"]["questions"] == 214
    assert result["summary"]["proposed_tags"] == 314
    assert result["database_writes"] == 0
    for question in result["questions"]:
        assert question["review_status"] == "PENDING" and not question["ready_for_apply"]
        assert len(question["source_record_sha256"]) == 64
        assert sum(t["weight"] for t in question["proposed_tags"]) == pytest.approx(1)
    assert json.dumps(result)


@pytest.mark.asyncio
async def test_question_publication_requires_review_and_an_active_diagnostic_release(
    db_session, tmp_path
):
    from app.modules.assessments.question_validation import (
        QuestionValidationEngine,
        ValidationResult,
    )

    await TaxonomySeeder.seed(db_session)
    await stage(db_session, tmp_path)
    skill = await db_session.scalar(
        select(Skill).where(
            Skill.taxonomy_version_id == uuid.UUID(VERSION_ID),
            Skill.code == "pronoun_usage.direct_object",
        )
    )
    data = SimpleNamespace(
        skill_tags=[
            {
                "skill_id": skill.id,
                "weight": 1,
                "role": "primary",
                "context": {**context(), "basis": "EDITORIAL_PROPOSAL"},
            }
        ],
        task_type_id=None,
    )
    result = ValidationResult()
    await QuestionValidationEngine._validate_skills(db_session, data, result, None)
    assert {e.code for e in result.errors} >= {
        "ERR_DIAGNOSTIC_REVIEW_PENDING",
        "ERR_DIAGNOSTIC_RELEASE_INACTIVE",
    }

    # Confirming a target does not activate its taxonomy. Both gates must pass.
    data.skill_tags[0]["context"]["basis"] = "REVIEWED"
    reviewed = ValidationResult()
    await QuestionValidationEngine._validate_skills(db_session, data, reviewed, None)
    assert "ERR_DIAGNOSTIC_RELEASE_INACTIVE" in {e.code for e in reviewed.errors}
    assert "ERR_DIAGNOSTIC_REVIEW_PENDING" not in {e.code for e in reviewed.errors}

    from app.modules.admin.taxonomy_schemas import TaxonomyVersionUpdate
    from app.modules.admin.taxonomy_service import TaxonomyService

    await TaxonomyService.update_version(
        db_session,
        uuid.UUID(VERSION_ID),
        TaxonomyVersionUpdate(status=TaxonomyLifecycleStatus.ACTIVE),
    )
    active = ValidationResult()
    await QuestionValidationEngine._validate_skills(db_session, data, active, None)
    assert not active.errors
    assert (
        await db_session.scalar(
            select(func.count(TaxonomyVersion.id)).where(
                TaxonomyVersion.status == TaxonomyLifecycleStatus.ACTIVE
            )
        )
        == 1
    )


@pytest.mark.asyncio
async def test_strengths_and_weaknesses_do_not_invent_a_weakness_or_label_uncalibrated_results(
    db_session,
):
    from app.modules.learning.models import StudentSkill
    from app.modules.learning.strengths_weaknesses import StrengthsWeaknessesService
    from app.modules.users.models import User

    user = User(email="diagnostic-confidence@example.test", role="student", is_active=True)
    db_session.add(user)
    await db_session.flush()
    skills = [
        Skill(code=f"confidence-{i}", name=f"Confidence {i}", is_assessable=True) for i in range(2)
    ]
    db_session.add_all(skills)
    await db_session.flush()
    db_session.add_all(
        [
            StudentSkill(
                user_id=user.id,
                skill_id=skills[0].id,
                mastery_score=90,
                attempts_count=5,
                confidence=0.8,
            ),
            StudentSkill(
                user_id=user.id,
                skill_id=skills[1].id,
                mastery_score=0,
                attempts_count=1,
                confidence=0.85,
            ),
        ]
    )
    await db_session.flush()
    report = await StrengthsWeaknessesService.analyze_skills(db_session, user.id)
    assert report["weakest_skills"] == []
    assert len(report["strongest_skills"]) == 1
    assert len(report["calibrating_skills"]) == 1


@pytest.mark.asyncio
async def test_learning_ingests_frozen_weighted_items_once_without_blame_on_supporting_tags(
    db_session, monkeypatch
):
    from unittest.mock import AsyncMock

    from app.modules.assessments.scoring import ScoreCalculationResult
    from app.modules.learning.activity import ActivityTracker
    from app.modules.learning.models import Mistake
    from app.modules.learning.recommendations_v2 import RecommendationEngineV2
    from app.modules.learning.service import LearningService
    from app.modules.users.models import User

    user = User(email="diagnostic-pipeline@example.test", role="student", is_active=True)
    version = TaxonomyVersion(version="diag-learning-test", name="Learning", status="active")
    db_session.add_all([user, version])
    await db_session.flush()
    skills = [
        Skill(
            code=f"pipeline-{i}",
            name=f"Target {i}",
            taxonomy_version_id=version.id,
            dimension=SkillDimension.LANGUAGE,
            is_assessable=True,
        )
        for i in range(3)
    ]
    db_session.add_all(skills)
    await db_session.flush()
    question = Question(
        prompt="A quelle heure ?",
        points=1,
        question_type="single_choice",
        response_type="single_choice",
        options=[QuestionOption(content="9 heures", is_correct=True, order_index=0)],
        skill_tags=[QuestionSkillTag(skill_id=skills[2].id, weight=1, role="primary")],
    )
    db_session.add(question)
    await db_session.flush()
    snapshot = {
        "points": 1,
        "stimulus": {"content_text": "Le musée ouvre à 9 heures."},
        "skill_tags": [
            {"skill_id": str(skills[0].id), "weight": 0.8, "role": "primary", "context": context()},
            {
                "skill_id": str(skills[1].id),
                "weight": 0.2,
                "role": "secondary",
                "context": context("SUPPORTING"),
            },
        ],
    }
    answer = AttemptAnswer(
        id=uuid.uuid4(),
        question_id=question.id,
        text_response="10 heures",
        is_correct=False,
        points_awarded=0,
        scoring_status="incorrect",
        question_version=QuestionVersion(
            question_id=question.id, version=1, snapshot_payload=snapshot
        ),
    )
    attempt = SimpleNamespace(
        id=uuid.uuid4(),
        user_id=user.id,
        assessment_id=uuid.uuid4(),
        assessment_version_id=uuid.uuid4(),
    )
    assessment = SimpleNamespace(
        id=attempt.assessment_id,
        title="Diagnostic",
        sections=[SimpleNamespace(questions=[question])],
    )
    score = ScoreCalculationResult(
        total_points=0,
        max_points=1,
        percentage=0,
        is_passed=False,
        estimated_level="A1",
        skill_scores={
            str(skills[i].id): {"percentage": 0, "earned": 0, "max": weight}
            for i, weight in enumerate((0.8, 0.2))
        },
        evaluated_answers=[answer],
    )
    monkeypatch.setattr(ActivityTracker, "record_activity", AsyncMock())
    monkeypatch.setattr(RecommendationEngineV2, "generate_recommendations", AsyncMock())
    monkeypatch.setattr(ReadinessEngine, "recalculate_student_readiness", AsyncMock())
    await LearningService.process_assessment_submission(db_session, attempt, assessment, score)
    await LearningService.process_assessment_submission(db_session, attempt, assessment, score)
    rows = (
        await db_session.scalars(select(SkillEvidence).where(SkillEvidence.student_id == user.id))
    ).all()
    assert len(rows) == 2  # no duplicate assessment summary or repeat submission
    assert {r.skill_id for r in rows} == {skills[0].id, skills[1].id}
    assert sorted(r.weight for r in rows) == [0.2, 0.8]
    assert all(r.metadata_payload["attribution"] == "ASSOCIATED_ITEM_OUTCOME" for r in rows)
    mistakes = (await db_session.scalars(select(Mistake).where(Mistake.user_id == user.id))).all()
    assert [m.skill_id for m in mistakes] == [skills[0].id]


def test_weighted_skill_scores_keep_question_marks_separate_from_diagnostic_contribution():
    target, other = uuid.uuid4(), uuid.uuid4()
    questions = []
    answers = []
    for weight, correct in [(0.8, False), (0.2, True)]:
        q = Question(
            id=uuid.uuid4(),
            prompt="Question",
            points=1,
            question_type="single_choice",
            response_type="single_choice",
        )
        right, wrong = uuid.uuid4(), uuid.uuid4()
        q.options = [
            QuestionOption(id=right, content="Oui", is_correct=True, order_index=0),
            QuestionOption(id=wrong, content="Non", is_correct=False, order_index=1),
        ]
        q.skill_tags = [
            QuestionSkillTag(
                skill_id=target, weight=weight, role="primary" if weight > 0.5 else "secondary"
            ),
            QuestionSkillTag(
                skill_id=other, weight=1 - weight, role="secondary" if weight > 0.5 else "primary"
            ),
        ]
        questions.append(q)
        answers.append(
            AttemptAnswer(question_id=q.id, selected_option_id=right if correct else wrong)
        )
    result = ScoringEngine.calculate_score(
        SimpleNamespace(
            sections=[SimpleNamespace(questions=questions)],
            scoring_policy=ScoringPolicy.STANDARD_POINTS,
            pass_percentage=None,
        ),
        answers,
    )
    assert result.percentage == 50
    assert result.skill_scores[str(target)]["percentage"] == 20
    assert result.skill_scores[str(other)]["percentage"] == 80


@pytest.mark.asyncio
async def test_fresh_bootstrap_uses_managed_skills_without_reintroducing_legacy_nodes(db_session):
    from app.modules.assessments.seed import seed_demo_assessments

    await TaxonomySeeder.seed(db_session)
    before = await db_session.scalar(select(func.count(Skill.id)))
    await seed_demo_assessments(db_session)
    assert await db_session.scalar(select(func.count(Skill.id))) == before
    questions = (await db_session.scalars(select(Question))).all()
    assert questions


@pytest.mark.asyncio
async def test_weakness_view_uses_document_calibration_instead_of_retake_count(db_session):
    from app.modules.learning.models import StudentSkill
    from app.modules.learning.readiness_models import ReadinessProfile
    from app.modules.learning.strengths_weaknesses import StrengthsWeaknessesService
    from app.modules.users.models import User

    user = User(email="retake-view@example.test", role="student", is_active=True)
    family = Skill(code="diagnostic-family-view", name="Famille", is_assessable=False)
    db_session.add_all([user, family])
    await db_session.flush()
    leaf = Skill(code="diagnostic-leaf-view", name="Cible", parent_id=family.id, is_assessable=True)
    db_session.add(leaf)
    await db_session.flush()
    db_session.add_all(
        [
            StudentSkill(
                user_id=user.id,
                skill_id=family.id,
                mastery_score=0,
                attempts_count=20,
                confidence=0.9,
            ),
            StudentSkill(
                user_id=user.id,
                skill_id=leaf.id,
                mastery_score=0,
                attempts_count=20,
                confidence=0.9,
            ),
            ReadinessProfile(
                student_id=user.id,
                summary_skills={
                    str(leaf.id): {
                        "weighting_model": WEIGHTING_MODEL,
                        "estimate": 0,
                        "confidence": 0.1,
                        "insufficient_data": True,
                        "confidence_label": "insufficient_data",
                    }
                },
            ),
        ]
    )
    await db_session.flush()
    result = await StrengthsWeaknessesService.analyze_skills(db_session, user.id)
    assert result["weakest_skills"] == []
    assert [s["skill_id"] for s in result["calibrating_skills"]] == [leaf.id]


@pytest.mark.asyncio
async def test_recommendations_cap_retake_confidence_and_reduce_an_overstated_priority(db_session):
    from app.modules.learning.enums import RecommendationStatus, RecommendationType
    from app.modules.learning.models import Recommendation, StudentSkill
    from app.modules.learning.recommendations_v2 import RecommendationEngineV2
    from app.modules.users.models import User

    user = User(email="retake-recommendation@example.test", role="student", is_active=True)
    family = Skill(code="diagnostic-family-rec", name="Famille", is_assessable=False)
    db_session.add_all([user, family])
    await db_session.flush()
    leaf = Skill(
        code="diagnostic-leaf-rec",
        name="Distinguer un délai d’une durée",
        parent_id=family.id,
        is_assessable=True,
    )
    db_session.add(leaf)
    await db_session.flush()
    db_session.add(
        StudentSkill(
            user_id=user.id, skill_id=leaf.id, mastery_score=0, attempts_count=20, confidence=0.9
        )
    )
    old = Recommendation(
        user_id=user.id,
        skill_id=leaf.id,
        recommendation_type=RecommendationType.REVIEW,
        entity_type="subskill",
        entity_id=leaf.id,
        reason="Faiblesse confirmée",
        priority=90,
        status=RecommendationStatus.ACTIVE,
    )
    db_session.add(old)
    for _ in range(20):
        row = evidence("same-document", 0)
        row.student_id = user.id
        row.skill_id = leaf.id
        db_session.add(row)
    await db_session.flush()
    await RecommendationEngineV2.generate_recommendations(db_session, user.id)
    assert old.priority <= 45
    assert "en cours de diagnostic" in old.reason
    assert "Faiblesse confirmée" not in old.reason
    for cluster in ("new-document-1", "new-document-2"):
        row = evidence(cluster, 0)
        row.student_id = user.id
        row.skill_id = leaf.id
        db_session.add(row)
    await db_session.flush()
    await RecommendationEngineV2.generate_recommendations(db_session, user.id)
    assert "Faiblesse émergente" in old.reason
    assert "3 document(s) distinct(s)" in old.reason


@pytest.mark.asyncio
async def test_small_diagnostic_weights_are_preserved_when_evidence_is_written(db_session):
    from app.modules.users.models import User

    user = User(email="small-weight@example.test", role="student", is_active=True)
    skill = Skill(code="small-weight-target", name="Cible", is_assessable=True)
    db_session.add_all([user, skill])
    await db_session.flush()
    row = await ReadinessEngine.ingest_evidence(
        db=db_session,
        student_id=user.id,
        skill_id=skill.id,
        source_type="assessment_item",
        source_id=uuid.uuid4(),
        raw_score=0,
        normalized_score=0,
        confidence=0.55,
        weight=0.03,
        observed_at=datetime.datetime.now(datetime.UTC),
        metadata_payload={
            "weighting_model": WEIGHTING_MODEL,
            "document_cluster": "independent-document",
        },
    )
    assert row.weight == 0.03
    assert row.calculation_version == ReadinessEngine.CALCULATION_VERSION


@pytest.mark.asyncio
async def test_archived_source_catalog_still_allows_draft_import_after_upgrade(db_session):
    from pathlib import Path

    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.modules.admin.bank_import_service import database_dry_run
    from app.modules.admin.bank_package import prepare_bank

    await TaxonomySeeder.seed(db_session)
    original = await db_session.scalar(
        select(TaxonomyVersion).where(TaxonomyVersion.version == "v1")
    )
    original.status = TaxonomyLifecycleStatus.ARCHIVED
    db_session.add(
        TaxonomyVersion(
            version="upgraded-diagnostic-release",
            name="New active release",
            status=TaxonomyLifecycleStatus.ACTIVE,
        )
    )
    await db_session.commit()
    report = await database_dry_run(
        async_sessionmaker(db_session.bind, expire_on_commit=False),
        prepare_bank(Path(__file__).parent / "fixtures/portable_bank_v21.json"),
    )
    assert report.valid
    assert report.issue_counts.get("ARCHIVED_SOURCE_TAXONOMY") == 1


@pytest.mark.asyncio
async def test_activating_new_release_preserves_history_and_hides_retired_guidance(db_session):
    from app.modules.learning.enums import RecommendationStatus, RecommendationType
    from app.modules.learning.models import Recommendation, StudentSkill
    from app.modules.learning.service import LearningService
    from app.modules.learning.strengths_weaknesses import StrengthsWeaknessesService
    from app.modules.users.models import User

    user = User(email="taxonomy-upgrade-guidance@example.test", role="student", is_active=True)
    old_release = TaxonomyVersion(
        version="old-guidance", name="Old", status=TaxonomyLifecycleStatus.ARCHIVED
    )
    current = TaxonomyVersion(
        version="new-guidance", name="Current", status=TaxonomyLifecycleStatus.ACTIVE
    )
    db_session.add_all([user, old_release, current])
    await db_session.flush()
    old_skill = Skill(
        code="same-code",
        name="Ancien objectif",
        taxonomy_version_id=old_release.id,
        is_assessable=True,
    )
    new_skill = Skill(
        code="same-code", name="Nouvel objectif", taxonomy_version_id=current.id, is_assessable=True
    )
    db_session.add_all([old_skill, new_skill])
    await db_session.flush()
    for skill in (old_skill, new_skill):
        db_session.add(
            StudentSkill(
                user_id=user.id,
                skill_id=skill.id,
                mastery_score=0,
                attempts_count=10,
                confidence=0.9,
            )
        )
        db_session.add(
            Recommendation(
                user_id=user.id,
                skill_id=skill.id,
                recommendation_type=RecommendationType.REVIEW,
                entity_type="skill",
                entity_id=skill.id,
                reason="Exercice ciblé",
                priority=50,
                status=RecommendationStatus.ACTIVE,
            )
        )
    await db_session.flush()
    insight = await StrengthsWeaknessesService.analyze_skills(db_session, user.id)
    assert len(insight["all_skills"]) == 2
    assert [s["skill_id"] for s in insight["weakest_skills"]] == [new_skill.id]
    recommendations = await LearningService.get_student_recommendations(db_session, user.id)
    assert [r["skill_id"] for r in recommendations] == [new_skill.id]
    assert (
        await db_session.scalar(
            select(func.count(Recommendation.id)).where(Recommendation.user_id == user.id)
        )
        == 2
    )


@pytest.mark.parametrize("response_type", ["long_text", "spoken_response", "short_text"])
def test_pending_evaluation_is_not_a_diagnostic_skill_failure(response_type):
    question = Question(
        id=uuid.uuid4(),
        prompt="Production",
        points=1,
        question_type="text_input",
        response_type=response_type,
        options=[],
        skill_tags=[
            QuestionSkillTag(skill_id=uuid.uuid4(), weight=1, role="primary", context=context())
        ],
    )
    answer = AttemptAnswer(
        question_id=question.id, text_response="Réponse en attente de correction."
    )
    result = ScoringEngine.calculate_score(
        SimpleNamespace(
            sections=[SimpleNamespace(questions=[question])],
            scoring_policy=ScoringPolicy.STANDARD_POINTS,
            pass_percentage=None,
        ),
        [answer],
    )
    assert result.evaluated_answers[0].is_correct is None
    assert result.skill_scores == {}
