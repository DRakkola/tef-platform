"""Tests for the adaptive reading diagnostic exam."""

from __future__ import annotations

import uuid

import pytest
from httpx import AsyncClient
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.modules.admin.enums import TaxonomyLifecycleStatus
from app.modules.admin.models import SkillModality, TaxonomyVersion
from app.modules.assessments.diagnostic_service import (
    PRIOR_SD,
    _sigmoid,
    estimate_ability,
    outcome_is_correct,
    select_anchor_question,
    select_next_question,
    should_stop,
)
from app.modules.assessments.enums import (
    AssessmentType,
    NavigationPolicy,
    QuestionType,
    ScoringPolicy,
)
from app.modules.assessments.models import (
    Assessment,
    Question,
    QuestionOption,
    QuestionSkillTag,
    Skill,
    Stimulus,
)
from app.modules.assessments.schemas import AdaptiveDiagnosticConfig
from app.modules.users.models import User


async def _make_reading_pool_question(
    db_session: AsyncSession,
    *,
    target_cefr: str = "A2",
    difficulty: int = 3,
    correct_is_a: bool = True,
    stimulus: Stimulus | None = None,
    skill_domain: str = "reasoning",
) -> Question:
    skill = Skill(
        code=f"RSN-{uuid.uuid4().hex[:8]}",
        name="Reading reasoning",
        domain=skill_domain,
        category=None,
        is_assessable=True,
        is_active=True,
    )
    db_session.add(skill)
    q = Question(
        prompt=f"Question {uuid.uuid4().hex[:6]}",
        question_type=QuestionType.SINGLE_CHOICE,
        response_type="single_choice",
        target_cefr=target_cefr,
        difficulty=difficulty,
        points=1,
        status="published",
        version=1,
        stimulus_id=stimulus.id if stimulus else None,
    )
    db_session.add(q)
    await db_session.flush()
    tag = QuestionSkillTag(
        question_id=q.id,
        skill_id=skill.id,
        role="primary",
        weight=1.0,
    )
    db_session.add(tag)
    opt_a = QuestionOption(
        question_id=q.id,
        content="A",
        order_index=0,
        is_correct=correct_is_a,
    )
    opt_b = QuestionOption(
        question_id=q.id,
        content="B",
        order_index=1,
        is_correct=not correct_is_a,
    )
    db_session.add_all([opt_a, opt_b])
    await db_session.flush()
    return q


@pytest.mark.asyncio
async def test_adaptive_config_schema_and_defaults() -> None:
    cfg = AdaptiveDiagnosticConfig()
    assert cfg.initial_theta == -0.5
    assert cfg.min_items == 10
    assert cfg.max_items == 15
    assert cfg.anchor_items == 4
    assert cfg.se_stop == 0.5

    cfg2 = AdaptiveDiagnosticConfig.from_assessment({"initial_theta": -0.3, "min_items": 12})
    assert cfg2.initial_theta == -0.3
    assert cfg2.min_items == 12
    assert cfg2.max_items == 15  # default

    with pytest.raises(ValidationError):
        AdaptiveDiagnosticConfig(min_items=20, max_items=10)

    with pytest.raises(ValidationError):
        AdaptiveDiagnosticConfig(anchor_items=12)

    band = AdaptiveDiagnosticConfig().theta_to_band(-2.0)
    assert band == "A1"
    assert cfg.theta_to_band(2.0) == "C2"


@pytest.mark.asyncio
async def test_diagnostic_engine_estimation_and_stop_rules() -> None:
    cfg = AdaptiveDiagnosticConfig()
    theta, se = estimate_ability([], cfg)
    assert theta == cfg.initial_theta
    assert se == PRIOR_SD  # prior-only uncertainty
    assert (
        should_stop(answered_count=9, standard_error=0.3, pool_exhausted=False, config=cfg) is False
    )
    assert (
        should_stop(answered_count=10, standard_error=0.6, pool_exhausted=False, config=cfg)
        is False
    )
    assert (
        should_stop(answered_count=10, standard_error=0.5, pool_exhausted=False, config=cfg) is True
    )
    assert (
        should_stop(answered_count=5, standard_error=0.1, pool_exhausted=False, config=cfg) is False
    )
    assert (
        should_stop(answered_count=15, standard_error=1.0, pool_exhausted=False, config=cfg) is True
    )
    assert (
        should_stop(answered_count=3, standard_error=0.1, pool_exhausted=True, config=cfg) is True
    )


@pytest.mark.asyncio
async def test_diagnostic_selection_deterministic_no_repeat(
    db_session: AsyncSession,
) -> None:
    cfg = AdaptiveDiagnosticConfig()
    q1 = await _make_reading_pool_question(db_session, target_cefr="A2", difficulty=1)
    q2 = await _make_reading_pool_question(db_session, target_cefr="A2", difficulty=2)
    q3 = await _make_reading_pool_question(db_session, target_cefr="B1", difficulty=3)
    q4 = await _make_reading_pool_question(db_session, target_cefr="B1", difficulty=4)
    q5 = await _make_reading_pool_question(db_session, target_cefr="B2", difficulty=5)
    await db_session.commit()
    for q in (q1, q2, q3, q4, q5):
        await db_session.refresh(q)

    pool = [q1, q2, q3, q4, q5]
    a1 = select_anchor_question(pool, delivered_count=0, config=cfg)
    a2 = select_anchor_question(pool, delivered_count=1, config=cfg)
    a3 = select_anchor_question(pool, delivered_count=2, config=cfg)
    a4 = select_anchor_question(pool, delivered_count=3, config=cfg)
    assert a1.difficulty <= a2.difficulty <= a3.difficulty <= a4.difficulty
    assert a1.difficulty < a4.difficulty

    chosen = select_next_question(
        pool,
        delivered_ids={q1.id},
        covered_skills=set(),
        theta=-0.5,
        config=cfg,
    )
    assert chosen is not None
    assert chosen.id != q1.id

    assert outcome_is_correct(q1, None) is False
    assert _sigmoid(0.0) == 0.5


@pytest.mark.asyncio
async def test_diagnostic_pool_filter(
    db_session: AsyncSession,
) -> None:
    # Valid reading pool
    ok = await _make_reading_pool_question(db_session, target_cefr="B1", difficulty=3)
    # Listening task type not allowed by response_type/scope in effect? response_type must be single_choice
    bad_rt = Question(
        prompt="bad rt",
        question_type=QuestionType.SINGLE_CHOICE,
        response_type="multiple_choice",
        target_cefr="B1",
        difficulty=3,
        points=1,
        status="published",
        version=1,
    )
    db_session.add(bad_rt)
    await db_session.flush()
    skill = Skill(
        code=f"X-{uuid.uuid4().hex[:8]}",
        name="x",
        domain="reasoning",
        is_active=True,
    )
    db_session.add(skill)
    await db_session.flush()
    db_session.add(QuestionSkillTag(question_id=bad_rt.id, skill_id=skill.id, role="primary"))
    db_session.add_all(
        [QuestionOption(question_id=bad_rt.id, content="A", order_index=0, is_correct=True)]
    )
    # Advanced CEFR
    advanced = await _make_reading_pool_question(db_session, target_cefr="C1", difficulty=3)
    # No reasoning skill
    no_reason = await _make_reading_pool_question(
        db_session, target_cefr="A2", difficulty=2, skill_domain="listening"
    )
    await db_session.commit()
    for q in (ok, bad_rt, advanced, no_reason):
        await db_session.refresh(q)
    from app.modules.assessments.diagnostic_service import load_reading_pool

    pool = await load_reading_pool(db_session, statuses=("published",))
    ids = {q.id for q in pool}
    assert ok.id in ids
    assert bad_rt.id not in ids
    assert advanced.id in ids
    assert no_reason.id not in ids


@pytest.mark.asyncio
async def test_reading_pool_uses_assessable_reading_skills_from_the_active_release(db_session):
    from app.modules.assessments.diagnostic_service import load_reading_pool

    legacy = await _make_reading_pool_question(db_session, target_cefr="B1", difficulty=3)
    active_question = await _make_reading_pool_question(db_session, target_cefr="B1", difficulty=3)
    inactive_question = await _make_reading_pool_question(
        db_session, target_cefr="B1", difficulty=3
    )
    taxonomy = TaxonomyVersion(
        version="reading-test-active", name="Reading test", status=TaxonomyLifecycleStatus.ACTIVE
    )
    db_session.add(taxonomy)
    await db_session.flush()
    for question in (active_question, inactive_question):
        tag = await db_session.scalar(
            select(QuestionSkillTag).where(QuestionSkillTag.question_id == question.id)
        )
        skill = await db_session.get(Skill, tag.skill_id)
        skill.taxonomy_version_id = taxonomy.id
        skill.domain = "grammar"
        skill.is_active = question.id == active_question.id
        db_session.add(SkillModality(skill_id=skill.id, modality="reading"))
    await db_session.flush()
    pool = await load_reading_pool(db_session)
    assert {question.id for question in pool} == {active_question.id}
    assert legacy.id not in {question.id for question in pool}


@pytest.mark.asyncio
async def test_diagnostic_attempt_flow(
    client: AsyncClient,
    db_session: AsyncSession,
    test_student: User,
) -> None:
    assessment = Assessment(
        title="Diagnostic de niveau — Lecture",
        description="test",
        assessment_type=AssessmentType.READING,
        duration_seconds=720,
        navigation_policy=NavigationPolicy.LINEAR,
        scoring_policy=ScoringPolicy.STANDARD_POINTS,
        max_attempts=1,
        pass_percentage=60,
        is_published=True,
        is_diagnostic=True,
        adaptive_config={"min_items": 10, "max_items": 15, "anchor_items": 4, "se_stop": 0.5},
        version=1,
    )
    db_session.add(assessment)
    await db_session.flush()
    for _ in range(12):
        q = await _make_reading_pool_question(
            db_session,
            target_cefr="A2" if _ < 4 else "B1" if _ < 8 else "B2",
            difficulty=2 + (_ % 4),
        )
        await db_session.refresh(q)
    await db_session.commit()

    token = create_access_token(subject=test_student.id, role=test_student.role.value)
    headers = {"Authorization": f"Bearer {token}"}

    # List should show diagnostic flag
    lst = await client.get("/api/v1/assessments?diagnostic=true", headers=headers)
    assert lst.status_code == 200
    data = lst.json()
    assert any(
        item["id"] == str(assessment.id) and item["is_diagnostic"] is True for item in data["items"]
    )

    # Start attempt
    start = await client.post(f"/api/v1/assessments/{assessment.id}/attempts", headers=headers)
    assert start.status_code == 201
    attempt = start.json()
    attempt_id = attempt["id"]
    assert attempt["status"] == "started"

    # First next delivers question 0 (anchor)
    n1 = await client.post(f"/api/v1/attempts/{attempt_id}/diagnostic/next", headers=headers)
    assert n1.status_code == 200
    j1 = n1.json()
    assert j1["finished"] is False
    assert j1["question"] is not None
    assert j1["order_index"] == 0
    assert j1["progress"]["min_items"] == 10
    assert j1["progress"]["max_items"] == 15

    q1_id = j1["question"]["id"]
    opt1_id = j1["question"]["options"][0]["id"]

    # Resume returns same unanswered question
    n1r = await client.post(f"/api/v1/attempts/{attempt_id}/diagnostic/next", headers=headers)
    assert n1r.status_code == 200
    j1r = n1r.json()
    assert j1r["finished"] is False
    assert j1r["question"]["id"] == q1_id
    assert j1r["order_index"] == 0

    # Answer
    ans1 = await client.put(
        f"/api/v1/attempts/{attempt_id}/answers/{q1_id}",
        headers=headers,
        json={"selected_option_id": opt1_id},
    )
    assert ans1.status_code == 200

    delivered = 1
    answered = 1
    last_q = q1_id
    # Answer through until stop
    for i in range(20):  # safety bound
        n = await client.post(f"/api/v1/attempts/{attempt_id}/diagnostic/next", headers=headers)
        assert n.status_code == 200
        nj = n.json()
        if nj["finished"]:
            break
        assert nj["question"] is not None
        qid = nj["question"]["id"]
        assert qid != last_q
        optid = nj["question"]["options"][0]["id"]
        await client.put(
            f"/api/v1/attempts/{attempt_id}/answers/{qid}",
            headers=headers,
            json={"selected_option_id": optid},
        )
        last_q = qid
        delivered += 1
        answered += 1
    else:
        assert False, "diagnostic did not finish"

    j4 = nj  # finished payload
    assert j4["finished"] is True
    assert j4["question"] is None

    # Results available
    res = await client.get(f"/api/v1/attempts/{attempt_id}/results", headers=headers)
    assert res.status_code == 200
    rj = res.json()
    assert rj["score"]["estimated_level"] in {"A2", "B1", "B2"}
    assert "sections" in rj


@pytest.mark.asyncio
async def test_diagnostic_not_diagnostic_attempt_errors(
    client: AsyncClient,
    db_session: AsyncSession,
    test_student: User,
) -> None:
    assessment = Assessment(
        title="Normal Reading",
        description="test",
        assessment_type=AssessmentType.READING,
        duration_seconds=600,
        navigation_policy=NavigationPolicy.LINEAR,
        scoring_policy=ScoringPolicy.STANDARD_POINTS,
        max_attempts=1,
        pass_percentage=60,
        is_published=True,
        is_diagnostic=False,
        version=1,
    )
    db_session.add(assessment)
    await db_session.commit()
    await db_session.refresh(assessment)
    token = create_access_token(subject=test_student.id, role=test_student.role.value)
    headers = {"Authorization": f"Bearer {token}"}
    start = await client.post(f"/api/v1/assessments/{assessment.id}/attempts", headers=headers)
    attempt_id = start.json()["id"]
    n = await client.post(f"/api/v1/attempts/{attempt_id}/diagnostic/next", headers=headers)
    assert n.status_code == 400


@pytest.mark.asyncio
async def test_admin_diagnostic_fields(
    client: AsyncClient,
    db_session: AsyncSession,
    test_admin: User,
) -> None:
    assessment = Assessment(
        title="D",
        description="d",
        assessment_type=AssessmentType.READING,
        duration_seconds=600,
        navigation_policy=NavigationPolicy.LINEAR,
        scoring_policy=ScoringPolicy.STANDARD_POINTS,
        max_attempts=1,
        pass_percentage=60,
        is_published=True,
        is_diagnostic=False,
        version=1,
    )
    db_session.add(assessment)
    await db_session.commit()
    await db_session.refresh(assessment)
    token = create_access_token(subject=test_admin.id, role=test_admin.role.value)
    headers = {"Authorization": f"Bearer {token}"}
    resp = await client.put(
        f"/api/v1/admin/content/assessments/{assessment.id}",
        headers=headers,
        json={"is_diagnostic": True, "adaptive_config": {"min_items": 12}},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["is_diagnostic"] is True
    assert body["adaptive_config"]["min_items"] == 12


@pytest.mark.asyncio
@pytest.mark.parametrize("public_route", [False, True])
@pytest.mark.parametrize("cloze", [False, True])
async def test_diagnostic_distinguishes_cloze_sets_from_independent_comparison_questions(
    client, db_session, test_student, public_route, cloze
):
    from app.modules.admin.bank_service import BankContentService
    from app.modules.assessments.bank_schemas import (
        GroupQuestionInput,
        GroupStimulusInput,
        QuestionGroupWrite,
    )

    documents = [
        Stimulus(
            title=f"Transport {letter}",
            content_hash=uuid.uuid4().hex,
            modality="reading",
            content_text=f"Description du transport {letter}",
        )
        for letter in "ABCD"
    ]
    if cloze:
        documents[0].content_text = "Le [1] arrive [2]."
        documents[0].content_blocks = [
            {
                "block_id": "text",
                "type": "paragraph",
                "audience": "CANDIDATE",
                "runs": [
                    {"type": "text", "text": "Le "},
                    {"type": "gap", "gap_id": "g1"},
                    {"type": "text", "text": " arrive "},
                    {"type": "gap", "gap_id": "g2"},
                ],
            }
        ]
    db_session.add_all(documents)
    await db_session.flush()
    questions = [
        await _make_reading_pool_question(db_session, stimulus=documents[0], difficulty=1)
        for _ in range(2)
    ]
    if cloze:
        for index, question in enumerate(questions):
            question.bank_payload = {
                "targets": [
                    {
                        "kind": "GAP",
                        "stimulus": {"id": str(documents[0].id), "revision": 1},
                        "block_id": "text",
                        "gap_id": f"g{index + 1}",
                    }
                ]
            }
    for _ in range(12):
        await _make_reading_pool_question(db_session, difficulty=5)
    await BankContentService.write_group(
        db_session,
        QuestionGroupWrite(
            title="Internal comparison group",
            instruction="Comparez les quatre moyens de transport.",
            modality="reading",
            assembly_policy="KEEP_TOGETHER",
            stimuli=[
                GroupStimulusInput(stimulus_id=doc.id, display_label=f"Document {letter}")
                for doc, letter in zip(documents, "ABCD", strict=True)
            ],
            questions=[GroupQuestionInput(question_id=q.id) for q in questions],
        ),
    )
    assessment = Assessment(
        title="Diagnostic",
        assessment_type=AssessmentType.READING,
        duration_seconds=720,
        is_published=True,
        is_diagnostic=True,
        adaptive_config={"min_items": 10, "max_items": 15},
    )
    db_session.add(assessment)
    await db_session.commit()
    headers = {
        "Authorization": f"Bearer {create_access_token(subject=test_student.id, role=test_student.role.value)}"
    }
    start = await client.post(f"/api/v1/assessments/{assessment.id}/attempts", headers=headers)
    assert start.status_code == 201, start.text
    attempt_id = start.json()["id"]
    base = (
        f"/api/v1/guest/diagnostic/attempts/{attempt_id}"
        if public_route
        else f"/api/v1/attempts/{attempt_id}"
    )
    next_path = base + ("/next" if public_route else "/diagnostic/next")
    first = (await client.post(next_path, headers=headers)).json()
    assert len(first["questions"]) == (2 if cloze else 1)
    assert first["progress"]["delivered_count"] == 2
    for question in first["questions"]:
        assert [doc["display_label"] for doc in question["documents"]] == [
            f"Document {letter}" for letter in ("A" if cloze else "ABCD")
        ]
        assert bool(question["question_set_id"]) == cloze
        assert "is_correct" not in str(question)
        assert "bank_payload" not in str(question)
    selected = first["questions"][-1]
    answer = await client.put(
        f"{base}/answers/{selected['id']}",
        headers=headers,
        json={"selected_option_id": selected["options"][0]["id"]},
    )
    assert answer.status_code == 200, answer.text
    resumed = (await client.post(next_path, headers=headers)).json()
    assert len(resumed["questions"]) == (2 if cloze else 1)
    assert resumed["progress"]["delivered_count"] == 2
    if cloze:
        assert [q["id"] for q in resumed["questions"]] == [q["id"] for q in first["questions"]]
        assert resumed["saved_answers"] == {selected["id"]: selected["options"][0]["id"]}
    else:
        assert resumed["question"]["id"] != selected["id"]
        assert resumed["saved_answers"] == {}
        assert resumed["order_index"] == 1
    remaining = resumed["question"]
    answer = await client.put(
        f"{base}/answers/{remaining['id']}",
        headers=headers,
        json={"selected_option_id": remaining["options"][0]["id"]},
    )
    assert answer.status_code == 200
    following = (await client.post(next_path, headers=headers)).json()
    assert following["finished"] is False
    assert following["question"]["id"] not in {str(q.id) for q in questions}
    assert following["progress"]["answered_count"] == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("cloze", [False, True])
async def test_diagnostic_cap_groups_only_cloze_questions(client, db_session, test_student, cloze):
    import datetime

    from app.modules.assessments.enums import AttemptStatus
    from app.modules.assessments.models import Attempt, AttemptAnswer, AttemptDeliveredItem

    shared = Stimulus(
        title="Shared",
        content_hash=uuid.uuid4().hex,
        modality="reading",
        content_text="Un document commun.",
    )
    db_session.add(shared)
    await db_session.flush()
    for index in range(2):
        question = await _make_reading_pool_question(db_session, stimulus=shared)
        if cloze:
            question.bank_payload = {
                "targets": [
                    {
                        "kind": "GAP",
                        "stimulus": {"id": str(shared.id), "revision": 1},
                        "block_id": "text",
                        "gap_id": f"g{index + 1}",
                    }
                ]
            }
    assessment = Assessment(
        title="Diagnostic cap",
        assessment_type=AssessmentType.READING,
        duration_seconds=720,
        is_published=True,
        is_diagnostic=True,
        adaptive_config={"min_items": 10, "max_items": 10},
    )
    db_session.add(assessment)
    await db_session.flush()
    now = datetime.datetime.now(datetime.UTC)
    attempt = Attempt(
        assessment_id=assessment.id,
        user_id=test_student.id,
        status=AttemptStatus.STARTED,
        started_at=now,
        expires_at=now + datetime.timedelta(hours=1),
    )
    db_session.add(attempt)
    await db_session.flush()
    for index in range(9):
        question = await _make_reading_pool_question(db_session)
        option = await db_session.scalar(
            select(QuestionOption).where(
                QuestionOption.question_id == question.id, QuestionOption.is_correct.is_(True)
            )
        )
        db_session.add(
            AttemptDeliveredItem(
                attempt_id=attempt.id,
                question_id=question.id,
                order_index=index,
                stage=1,
                delivered_at=now,
            )
        )
        db_session.add(
            AttemptAnswer(
                attempt_id=attempt.id,
                question_id=question.id,
                selected_option_id=option.id,
                selected_option_ids=[],
            )
        )
    await db_session.commit()
    headers = {
        "Authorization": f"Bearer {create_access_token(subject=test_student.id, role=test_student.role.value)}"
    }
    response = await client.post(f"/api/v1/attempts/{attempt.id}/diagnostic/next", headers=headers)
    assert response.status_code == 200, response.text
    assert response.json()["finished"] is cloze
    assert response.json()["progress"]["delivered_count"] == (9 if cloze else 10)
