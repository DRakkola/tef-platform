from collections import Counter
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.core.exceptions import AppException
from app.modules.assessments.assembler import Candidate, Unit, assemble, exposure_window
from app.modules.assessments.template_config import Cell, TemplateConfig


def item(i, **kwargs):
    return replace(
        Candidate(UUID(int=i), UUID(int=100 + i), "CE2", "B2", 3, "single_choice", ("intent",)),
        **kwargs,
    )


def unit(*items):
    return Unit(str(items[0].id), items)


def run(config, pool, seed="abc", exclude=None):
    return assemble(config, pool, seed, exclude or set(), Counter())


def test_replay_and_variation():
    pool = [unit(item(i)) for i in range(10)]
    cfg = TemplateConfig(cells=[Cell(section="CE", count=3)])
    assert run(cfg, pool) == run(cfg, pool[::-1])
    assert len({tuple(run(cfg, pool, str(i))) for i in range(10)}) > 1


def test_atomic_bundle_overlapping_cells_and_coverage():
    pair = unit(item(1), item(2, level="B1", skills=("main",)))
    cfg = TemplateConfig(
        cells=[
            Cell(section="CE", count=1),
            Cell(section="CE", count=1, category="CE2", level="B2", difficulty=3),
        ],
        skills={"main": 1},
    )
    assert run(cfg, [unit(item(4)), pair]) == [pair]
    for pool in (
        [],
        [unit(item(3)), unit(item(4))],
        [unit(item(4)), unit(item(2, skills=("main",), difficulty=1, level="B1", category="CO1"))],
        [unit(item(1), item(2, skills=("main",), enemies=(item(1).id,)))],
    ):
        with pytest.raises(AppException, match="Impossible") as exc:
            run(cfg, pool)
        assert exc.value.code == "ASSEMBLY_INFEASIBLE" and exc.value.status_code == 409


def test_exposure_union_duplicate_stimulus_and_enemy():
    now = datetime.now(UTC)
    history = [(now - timedelta(days=5), {item(i).id}) for i in range(11)] + [
        (now - timedelta(days=35), {item(12).id})
    ]
    assert exposure_window(history, now) == {item(i).id for i in range(11)}
    assert exposure_window(history[-1:], now) == {item(12).id}
    cfg = TemplateConfig(cells=[Cell(section="CE", count=2)])
    q = item(1, stimulus=UUID(int=88))
    for second in (
        q,
        item(2, stimulus=q.stimulus),
        item(3, enemies=(q.id,)),
        item(4, difficulty=1),
    ):
        with pytest.raises(AppException):
            run(
                cfg,
                [unit(q), unit(second)],
                exclude={q.stimulus} if second.difficulty == 1 else set(),
            )


def test_official_budget_and_single_play():
    with pytest.raises(ValidationError):
        TemplateConfig(kind="SIMULATION_SECTION_CONFIG", cells=[Cell(section="CO", count=39)])
    cfg = TemplateConfig(kind="SIMULATION_SECTION_CONFIG", cells=[Cell(section="CO", count=40)])

    def pool(ms):
        return [
            unit(*(item(i, category="CO2", audio_event="shared", source_ms=ms) for i in range(40)))
        ]

    assert len(run(cfg, pool(2400000))[0].members) == 40
    for ms in (None, 2400001):
        with pytest.raises(AppException):
            run(cfg, pool(ms))


async def test_generated_attempt_is_frozen_and_exposure_cannot_charge(
    client, db_session, test_admin, admin_auth_headers, student_auth_headers
):
    from sqlalchemy import func, select
    from test_question_lifecycle import QuestionLifecycleService, _mapped_question

    from app.modules.admin.question_versioning import current_snapshot
    from app.modules.assessments.models import Attempt
    from app.modules.billing.learning_access_models import LearningUsage

    q, _, _, skill, _ = await _mapped_question(db_session, test_admin.id)
    await QuestionLifecycleService.publish_question(db_session, q.id, test_admin.id)
    pin = await current_snapshot(db_session, q)
    await db_session.commit()
    root = "/api/v1/admin/assessments"
    admin = admin_auth_headers
    student = student_auth_headers
    created = await client.post(
        root, json={"title": "Transfert B2", "duration_seconds": 1800}, headers=admin
    )
    assert created.status_code == 201, created.text
    key = created.json()["id"]
    url = f"{root}/{key}"
    plan = {"cells": [{"section": "CE", "level": "B2", "count": 1}], "skills": {skill.code: 1}}
    assert (await client.put(url + "/template", json=plan, headers=student)).status_code == 403
    locked = {"kind": "SIMULATION_SECTION_CONFIG", "cells": [{"section": "CE", "count": 40}]}
    blocked = await client.put(url + "/template", json=locked, headers=admin)
    assert (
        blocked.status_code == 409
        and blocked.json()["error"]["code"] == "SIMULATION_PROFILE_UNAPPROVED"
    )
    unsupported = {"cells": [{"section": "CE", "count": 1, "response": "ordering"}]}
    assert (await client.put(url + "/template", json=unsupported, headers=admin)).status_code == 422
    scarce = {"cells": [{"section": "CE", "count": 2}]}
    assert (await client.put(url + "/template", json=scarce, headers=admin)).status_code == 200
    report = await client.post(url + "/validate", headers=admin)
    assert not report.json()["is_valid"] and "Quota 1" in report.json()["errors"][0]["message"]
    saved = await client.put(url + "/template", json=plan, headers=admin)
    assert saved.status_code == 200, saved.text
    published = await client.post(url + "/publish", headers=admin)
    assert published.status_code == 200, published.text
    assert (await client.put(url + "/template", json=plan, headers=admin)).status_code == 409
    detail = f"/api/v1/assessments/{key}"
    start = detail + "/attempts"
    preview = (await client.get(detail, headers=student)).json()
    assert preview["planned_question_count"] == 1 and preview["sections"] == []
    assert "template_config" not in preview
    first = await client.post(start, headers=student)
    assert first.status_code == 201, first.text
    aid = first.json()["id"]
    attempt = await db_session.get(Attempt, UUID(aid))
    snapshot = attempt.form_snapshot
    assert snapshot["items"][0]["revision"] == str(pin.id)
    assert snapshot["items"][0]["stimulus_version"] == pin.snapshot_payload["stimulus_version_id"]

    def questions(r):
        assert r.status_code == 200, r.text
        assert "is_correct" not in r.text and "seed" not in r.text
        return r.json()["sections"][0]["questions"]

    before = questions(await client.get(detail, headers=student))
    assert before[0]["id"] == str(q.id)
    q.prompt = "Later draft"
    await db_session.commit()
    assert (await client.post(start, headers=student)).json()["id"] == aid
    assert before == questions(await client.get(detail, headers=student))
    path = f"/api/v1/attempts/{aid}"
    answer = await client.put(
        path + f"/answers/{q.id}",
        headers=student,
        json={"selected_option_id": before[0]["options"][0]["id"]},
    )
    assert answer.status_code == 200, answer.text
    result = await client.post(path + "/submit", headers=student)
    assert result.status_code == 200, result.text
    assert result.json()["score"]["percentage"] == 100
    assert (await client.get(path + "/results", headers=student)).json()["sections"][0][
        "questions"
    ][0]["prompt"] == before[0]["prompt"]

    async def totals():
        return [
            await db_session.scalar(select(func.count()).select_from(t))
            for t in (Attempt, LearningUsage)
        ]

    old = await totals()
    rejected = await client.post(start, headers=student)
    assert (
        rejected.status_code == 409 and rejected.json()["error"]["code"] == "ASSEMBLY_INFEASIBLE"
    ), rejected.text
    assert await totals() == old
    attempt.form_snapshot = {"seed": "different"}
    with pytest.raises(AppException) as err:
        await db_session.flush()
    assert err.value.code == "IMMUTABLE_CONTENT"
    await db_session.rollback()


def test_exact_quota_constraints_and_competing_skills():
    cfg = TemplateConfig(
        cells=[Cell(section="CE", count=1, level="B2", difficulty=3, category="CE2")],
        skills={"intent": 1},
    )
    wrong = [
        item(2, category="CE1"),
        item(3, difficulty=4),
        item(4, level="C1"),
        item(5, response="multiple_choice"),
        item(6, skills=("another",)),
    ]
    assert run(cfg, [unit(q) for q in [*wrong, item(1)]]) == [unit(item(1))]
    with pytest.raises(AppException):
        run(cfg, [unit(q) for q in wrong])
    with pytest.raises(ValidationError):
        Cell(section="CE", count=1, category="CO2")
    with pytest.raises(ValidationError):
        TemplateConfig.model_validate(
            {"cells": [{"section": "CE", "count": 1}], "question_ids": ["manual"]}
        )


def test_small_pool_never_splits_group_and_recovers_from_dead_end():
    cfg = TemplateConfig(cells=[Cell(section="CE", count=2)])
    pair = unit(item(1), item(2))
    for seed in range(20):
        assert run(cfg, [pair, unit(item(3))], str(seed)) == [pair]
    with pytest.raises(AppException):
        run(cfg, [pair], exclude={item(1).id})
