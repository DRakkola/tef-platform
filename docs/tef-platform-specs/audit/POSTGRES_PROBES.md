# Disposable PostgreSQL reproducer

These are audit experiments, separate from the project test suite. Use a **new local disposable PostgreSQL 17 cluster only**. The harness creates artificial learners and attempts, commits some fixtures, and temporarily changes statuses in the control transaction. It checks the connection target, uses testing settings and contains no credentials. Do not run against a populated instance. See [environment and results](VERIFICATION_LOG.md). To reproduce, save the Python block as `$d/probe.py` and run the four commands in order with the specified environment.

The ordinary service run uses real submit handlers with answers seeded directly. The expiry run models a fresh request with a separate session. The faults run deliberately substitutes the learning hook to exercise the caller’s rollback path. Its SQL experiment mirrors the conflict targets with synthetic payloads. It does not repair or execute the unreachable inserts in the application. Exit zero means the experiment completed, including captured exceptions.

```python
"""Audit-only reproduction on a new, isolated, migrated database. Writes synthetic fixtures."""

import asyncio, datetime as dt, os, sys, uuid
from sqlalchemy import select, text, func
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy.orm import selectinload

url = os.environ["DATABASE_URL"]
u = make_url(url)
if (u.host, u.port, u.username, u.database, os.environ.get("ENVIRONMENT")) != (
    "127.0.0.1",
    59679,
    "audit",
    "postgres",
    "testing",
) or os.environ.get("DIRECT_DATABASE_URL") != url:
    sys.exit("Requires the disposable audit cluster")
from app.main import app
from app.modules.assessments.seed import seed_demo_assessments
from app.modules.assessments.models import (
    Assessment,
    AssessmentSection,
    Question,
    Attempt,
    AttemptAnswer,
    AttemptScore,
)
from app.modules.assessments.enums import AssessmentType, CEFRLevel
from app.modules.assessments.service import AssessmentService as A
from app.modules.users.models import User
from app.modules.learning import evidence_contracts as c
from app.modules.learning.evidence_models import EvidenceEvent as E, EvidenceContribution as C
from app.modules.learning.evidence_projection import rebuild_shadow_mastery_projections as rebuild
from app.modules.learning.models import SkillAssessment
from app.modules.learning.journey_models import LearningCompletion

engine = create_async_engine(url)
session = async_sessionmaker(engine, expire_on_commit=False)


async def counts(db):
    return [
        await db.scalar(select(func.count()).select_from(x))
        for x in (AttemptScore, SkillAssessment, E, C, LearningCompletion)
    ]


async def submit(i, uid):
    async with session() as db:
        try:
            await A.submit_attempt(db, i, uid)
            await db.commit()
            return "committed"
        except Exception as exc:
            await db.rollback()
            import traceback

            last = traceback.extract_tb(exc.__traceback__)[-1]
            return (type(exc).__name__, str(exc).splitlines()[0][:130], last.name, last.lineno)


async def attempt():
    async with session() as db:
        await seed_demo_assessments(db)
        a = await db.scalar(
            select(Assessment)
            .where(Assessment.assessment_type == AssessmentType.READING)
            .options(
                selectinload(Assessment.sections)
                .selectinload(AssessmentSection.questions)
                .selectinload(Question.options)
            )
        )
        for case in ("correct", "wrong", "blank"):
            user = User(email=f"{uuid.uuid4()}@example.invalid")
            db.add(user)
            await db.flush()
            t = await A.create_attempt(db, a.id, user.id)
            if case != "blank":
                for s in a.sections:
                    for q in s.questions:
                        opt = next(o for o in q.options if o.is_correct == (case == "correct"))
                        db.add(
                            AttemptAnswer(
                                attempt_id=t.id, question_id=q.id, selected_option_id=opt.id
                            )
                        )
            await db.commit()
            print(case, "before", await counts(db))
            print("submit", await submit(t.id, user.id))
            print("retry pair", await asyncio.gather(submit(t.id, user.id), submit(t.id, user.id)))
            async with session() as fresh:
                print(case, "after", await counts(fresh), (await fresh.get(Attempt, t.id)).status)


async def control():
    uid = uuid.uuid4()
    async with session() as db:
        print("server", await db.scalar(text("show server_version")))
        print(
            "constraints",
            (
                await db.execute(
                    text(
                        """select conname,pg_get_constraintdef(oid) from pg_constraint where conrelid in ('evidence_events'::regclass,'evidence_contributions'::regclass) and contype in ('u','f')"""
                    )
                )
            ).all(),
        )
        events = []
        for outcome in c.ObjectiveOutcome:
            obj = c.ObjectiveResponse(
                attempt_item_id=uuid.uuid4(),
                activity_attempt_id=uuid.uuid4(),
                question_version_id=uuid.uuid4(),
                learner_id=uid,
                target_cefr=CEFRLevel.B2,
                source=c.EvidenceSource.FOCUSED_DRILL,
                outcome=outcome,
                skill_weights={"a": 0.7, "b": 0.3},
                exposure_index=1,
            )
            payload = c.build_objective_evidence(obj)
            event = E(
                **payload.model_dump(exclude={"contributions", "target_cefr", "attempt_item_id"}),
                created_at=dt.datetime.now(dt.UTC),
                policy_snapshot={"control": True},
            )
            db.add(event)
            await db.flush()
            events.append(event)
            for child in payload.contributions:
                db.add(C(event_id=event.id, **child.model_dump()))
        await db.commit()
        rows = (
            select(
                E.outcome,
                E.status,
                E.observation_weight,
                C.skill_code,
                C.contribution_weight,
                C.weighted_success,
                C.weighted_failure,
            )
            .outerjoin(C, C.event_id == E.id)
            .where(E.learner_id == uid)
            .order_by(E.outcome, C.skill_code)
        )
        print("ORM fixture", (await db.execute(rows)).all())
        await db.commit()

        async def shadow():
            return [
                (
                    p.skill_code,
                    p.alpha,
                    p.beta,
                    p.mastery_mean,
                    p.effective_evidence,
                    p.evidence_state.value,
                )
                for p in await rebuild(db)
                if p.learner_id == uid
            ]

        await db.execute(text("SET TRANSACTION READ ONLY"))
        first = await shadow()
        print("shadow", first, "equal", first == await shadow())
        await db.commit()
        events[0].status = "voided"
        await db.flush()
        print("void parent only", await shadow())
        await db.execute(
            text("update evidence_contributions set activation_state='voided' where event_id=:id"),
            {"id": events[0].id},
        )
        print("void child", await shadow())
        await db.execute(
            text(
                "update evidence_contributions set activation_state='superseded' where event_id=:id"
            ),
            {"id": events[1].id},
        )
        print("both inactive", await shadow())
        await db.rollback()
        from test_evidence_persistence_integration import _persist_event, _make_response

        try:
            await _persist_event(db, _make_response(uid))
        except Exception as exc:
            print("test helper", type(exc).__name__, str(exc).splitlines()[0][:250])
            await db.rollback()
        print(
            "zero-quality",
            c.project_mastery(
                uid,
                "a",
                CEFRLevel.B2,
                c.build_objective_evidence(
                    obj.model_copy(
                        update={
                            "outcome": c.ObjectiveOutcome.CORRECT,
                            "item_quality_factor": 0,
                            "quality_audit_ref": "fixture",
                        }
                    )
                ).contributions,
            ),
        )


async def expiry():
    async with session() as db:
        from app.modules.assessments.enums import AttemptStatus

        t = await db.scalar(
            select(Attempt)
            .where(Attempt.status == AttemptStatus.STARTED)
            .order_by(Attempt.started_at.desc())
        )
        i, uid = t.id, t.user_id
        t.expires_at = dt.datetime.now(dt.UTC) - dt.timedelta(seconds=1)
        await db.commit()
    async with session() as db:
        print("before GET", await counts(db))
        state = await A.get_attempt_state(db, i, uid)
        print("GET", state["status"])
        await db.commit()
    async with session() as db:
        print("after GET commit", await counts(db))
    print("retry", await submit(i, uid))
    async with session() as db:
        print("after retry", await counts(db))


async def faults():
    from unittest.mock import patch
    from app.modules.learning.service import LearningService
    from app.modules.assessments.enums import AttemptStatus

    async with session() as db:
        t = await db.scalar(
            select(Attempt)
            .where(Attempt.status == AttemptStatus.STARTED)
            .order_by(Attempt.started_at.desc())
        )
        i, uid = t.id, t.user_id
    for mode in ["unsigned", "child", "post"]:

        async def inject(db, attempt, **kwargs):
            response = c.ObjectiveResponse(
                attempt_item_id=uuid.uuid4(),
                activity_attempt_id=i,
                question_version_id=uuid.uuid4(),
                learner_id=uid,
                target_cefr=CEFRLevel.B2,
                source=c.EvidenceSource.VARIABLE_TEST,
                outcome=c.ObjectiveOutcome.INCORRECT,
                skill_weights={"a": 1},
                exposure_index=3 if mode == "unsigned" else 1,
                days_since_first_exposure=31,
            )
            payload = c.build_objective_evidence(response)
            event = E(
                **payload.model_dump(exclude={"contributions", "target_cefr", "attempt_item_id"}),
                created_at=dt.datetime.now(dt.UTC),
            )
            db.add(event)
            await db.flush()
            child = C(event_id=event.id, **payload.contributions[0].model_dump())
            if mode == "child":
                child.activation_state = "invalid"
            db.add(child)
            await db.flush()
            raise RuntimeError("post-insert failure")

        with patch.object(LearningService, "process_assessment_submission", inject):
            print(mode, await submit(i, uid))
        async with session() as db:
            print("after", await counts(db), (await db.get(Attempt, i)).status)
    key = str(uuid.uuid4())

    async def writer(skill):
        async with session() as db:
            await db.execute(
                text("""insert into evidence_events(id,learner_id,source,outcome,status,event_key,policy_version,created_at,observation_weight)
            values(:id,:uid,'variable_test','incorrect','mastery_evidence',:key,'glps-evidence-v1',now(),.9) on conflict(event_key) do nothing"""),
                dict(id=uuid.uuid4(), uid=uid, key=key),
            )
            eid = await db.scalar(
                text("select id from evidence_events where event_key=:key"), dict(key=key)
            )
            await db.execute(
                text("""insert into evidence_contributions(id,event_id,skill_code,cefr_level,event_key,activation_state,observation_weight,contribution_weight,weighted_failure)
            values(:id,:eid,:skill,'B2',:key,'active',.9,.9,.9) on conflict(event_id,skill_code,cefr_level) do nothing"""),
                dict(id=uuid.uuid4(), eid=eid, key=key, skill=skill),
            )
            await db.commit()
            return eid

    for skills in [("a", "a"), ("a", "b")]:
        ids = await asyncio.gather(*(writer(s) for s in skills))
        async with session() as db:
            print(
                skills,
                len(set(ids)),
                (
                    await db.execute(
                        select(func.count(), func.sum(C.contribution_weight)).where(
                            C.event_id == ids[0]
                        )
                    )
                ).one(),
            )


async def main():
    try:
        if "control" in sys.argv:
            await control()
        elif "faults" in sys.argv:
            await faults()
        elif "expiry" in sys.argv:
            await expiry()
        else:
            await attempt()
    finally:
        await engine.dispose()


asyncio.run(main())
```
