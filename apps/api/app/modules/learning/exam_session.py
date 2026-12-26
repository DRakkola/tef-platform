"""Session transitions over a locked SimulationRun. Domain services own answers and grading."""

import datetime as dt
from contextlib import asynccontextmanager
from copy import deepcopy
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.core.exceptions import AppException
from app.modules.assessments import timing
from app.modules.billing.learning_access import utc

from .journey_models import SimulationRun


def conflict() -> AppException:
    return AppException("Cette transition n’est pas autorisée.", "SESSION_TRANSITION_INVALID", 409)


class ExamSessionService:
    """A pinned plan and bounded timeline. Callers hold the run lock until commit."""

    @staticmethod
    async def owned(db, user_id, run_id):
        run = await db.scalar(
            select(SimulationRun)
            .where(SimulationRun.id == run_id, SimulationRun.user_id == user_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if not run:
            raise AppException("Simulation introuvable.", "SIMULATION_NOT_FOUND", 404)
        return run

    @staticmethod
    def plan(
        sections: set[str],
        events: list[dict[str, Any]],
        *,
        allowance: int,
        grant: dt.datetime,
        now: dt.datetime,
    ):
        """Internal exam profile. No default recovery policy or public official start."""
        if (
            not sections
            or not sections <= {"CE", "CO", "EE", "EO"}
            or type(allowance) is not int
            or allowance < 0
        ):
            raise conflict()
        parts = {k: v for k, v in timing.DURATIONS.items() if k[:2] in sections}
        hard = now + dt.timedelta(seconds=sum(parts.values()) + allowance)
        if grant < hard:
            raise conflict()
        return {
            "profile": "exam-v1",
            "parts": parts,
            "order": list(parts),
            "events": deepcopy(timing.schedule(events)) if "CO" in sections else [],
            "hard": hard.isoformat(),
            "started": now.isoformat(),
            "windows": {},
            "timeline": {},
        }

    @staticmethod
    def practice(content, grant, now):
        # Legacy practice permits independent starts, including overlapping drafts.
        parts = {k: v[3] for k, v in content.items()}
        if grant < now + dt.timedelta(seconds=sum(parts.values()) + timing.PRACTICE_PREP):
            raise conflict()
        return {
            "profile": "flexible-practice-v1",
            "parts": parts,
            "oral_b": timing.DURATIONS["EO_B"],
            "prep": timing.PRACTICE_PREP,
            "hard": grant.isoformat(),
            "started": now.isoformat(),
            "windows": {},
            "timeline": {"reserved": now.isoformat()},
        }

    def __init__(self, run):
        self.run = run
        self.data = deepcopy(run.timing_snapshot)
        self.windows = self.data["windows"]
        self.hard = dt.datetime.fromisoformat(self.data["hard"])

    def schedule_recovery(self, phase_end=None):
        due = [
            dt.datetime.fromisoformat(win["deadline"])
            for win in self.windows.values()
            if "end" not in win
        ]
        if phase_end:
            due.append(phase_end)
        self.run.next_transition_at = None if self.run.closed_at else min(due, default=None)

    def record(self, key, when):
        self.data["timeline"].setdefault(key, when.isoformat())
        self.run.timing_snapshot = deepcopy(self.data)

    def start(self, kind, now):
        if kind in self.windows:
            return
        if self.run.closed_at or kind not in self.data["parts"]:
            raise conflict()
        order = self.data.get("order")
        duration = self.data["parts"][kind]
        if order:
            if kind != order[len(self.windows)] or any(
                "end" not in w for w in self.windows.values()
            ):
                raise conflict()
            required = sum(self.data["parts"][k] for k in order[len(self.windows) :])
        else:
            required = duration + (self.data["prep"] if kind == "speaking" else 0)
        if now + dt.timedelta(seconds=required) > self.hard:
            raise conflict()
        if kind == "speaking":
            # The full duration must fit, but the first wakeup is the end of A.
            duration -= self.data["oral_b"]
        self.windows[kind] = {
            "start": now.isoformat(),
            "deadline": (now + dt.timedelta(seconds=duration)).isoformat(),
        }
        self.record(f"{kind}:active", now)
        if kind == "speaking":
            self.record("oral:1:active", now)
        self.schedule_recovery()

    def finish(self, kind, when, outcome):
        win = self.windows[kind]
        if "end" in win:
            return
        win.update(end=when.isoformat(), outcome=outcome)
        self.record(f"{kind}:{outcome}", when)

    def sync(self, now):
        """Catch up from stored boundaries even after multiple missed wakeups."""
        if self.run.closed_at:
            return
        for kind in self.data["order"]:
            if kind not in self.windows:
                self.start(kind, dt.datetime.fromisoformat(self.data["started"]))
            win = self.windows[kind]
            if "end" not in win:
                deadline = dt.datetime.fromisoformat(win["deadline"])
                phase = self.phase(now) if kind == "CO" else None
                if now < deadline:
                    self.schedule_recovery(phase[2] if phase else None)
                    return
                self.finish(kind, deadline, "expired")
            order = self.data["order"]
            index = order.index(kind) + 1
            if index < len(order):
                self.start(order[index], dt.datetime.fromisoformat(win["end"]))
        self.close("completed", dt.datetime.fromisoformat(win["end"]))

    def submit(self, kind, now):
        self.sync(now)
        win = self.windows.get(kind)
        if not win or win.get("outcome") == "expired":
            raise conflict()
        if win.get("outcome") == "submitted":
            return
        if self.run.closed_at or kind == "CO" and self.phase(now):
            raise conflict()
        self.finish(kind, now, "submitted")
        self.sync(now)

    def phase(self, now):
        win = self.windows.get("CO")
        if not win or "end" in win or self.run.closed_at:
            return None
        cursor = dt.datetime.fromisoformat(win["start"])
        for event in self.data["events"]:
            for label, field in (
                ("preview", "preview_ms"),
                ("audio", "audio_duration_ms"),
                ("response", "response_ms"),
                ("locked", "transition_gap_ms"),
            ):
                end = cursor + dt.timedelta(milliseconds=event.get(field, 0))
                if end == cursor:
                    continue
                key = f"CO:{event['event_id']}:{label}"
                if now < cursor:
                    return None
                if key not in self.data["timeline"]:
                    self.record(key, cursor)
                if now < end:
                    return event, label, end
                if key + ":expired" not in self.data["timeline"]:
                    self.record(key + ":expired", end)
                cursor = end
        return None

    def authorize(self, now, event_id, *, audio=False):
        phase = self.phase(now)
        if (
            not phase
            or phase[0]["event_id"] != event_id
            or phase[1] != ("audio" if audio else "response")
        ):
            raise conflict()
        if audio:
            key = f"played:{event_id}"
            if key in self.data["timeline"]:
                raise conflict()
            self.record(key, now)
        return phase[2]

    def close(self, outcome, when):
        if self.run.closed_at:
            return
        self.run.closed_at = when
        self.data["outcome"] = outcome
        self.record("closed", when)
        self.schedule_recovery()

    async def reconcile(self, db, parts, now):
        """Reconcile persisted domain clocks. Practice never invents a CE/CO split."""
        from app.modules.assessments.service import AssessmentService
        from app.modules.speaking.exam_service import SpeakingExamService
        from app.modules.writing.service import WritingService

        if self.data.get("order"):
            self.sync(now)
            return
        for part in parts:
            kind = part.kind
            win = self.windows.get(kind)
            if not win or "end" in win:
                continue
            if kind == "speaking":
                exam = await SpeakingExamService.get_exam(db, part.activity_id, self.run.user_id)
                for section in sorted(exam.sections, key=lambda section: section.sequence):
                    key = f"oral:{section.sequence}"
                    if section.started_at:
                        self.record(key + ":active", utc(section.started_at))
                        win["deadline"] = utc(section.expires_at).isoformat()
                    if section.completed_at:
                        self.record(key + ":end", utc(section.completed_at))
                if exam.status.value in {"cancelled", "failed", "expired"}:
                    self.finish(kind, utc(exam.completed_at) or now, exam.status.value)
                elif exam.completed_at:
                    self.finish(kind, utc(exam.completed_at), "completed")
                elif exam.status.value == "section_b_preparing":
                    win["phase"] = "preparation"
                    first = min(exam.sections, key=lambda s: s.sequence)
                    win["deadline"] = (
                        utc(first.completed_at) + dt.timedelta(seconds=self.data["prep"])
                    ).isoformat()
                else:
                    win["phase"] = "active"
                self.run.timing_snapshot = deepcopy(self.data)
                continue
            if kind == "comprehension":
                attempt = await AssessmentService.get_attempt(
                    db, part.activity_id, self.run.user_id
                )
            else:
                attempt, _ = await WritingService.get_attempt(
                    db, part.activity_id, self.run.user_id
                )
            if attempt.status.value == "abandoned":
                self.finish(kind, now, "abandoned")
            elif attempt.status.value == "expired":
                self.finish(kind, utc(attempt.expires_at), "expired")
            elif attempt.submitted_at:
                self.finish(kind, utc(attempt.submitted_at), "submitted")
        self.schedule_recovery()
        if all(self.windows.get(k, {}).get("end") for k in self.data["parts"]):
            self.data["outcome"] = "completed"
            self.record("finalized", now)

    async def abandon_open(self, db, parts, when):
        """Keep saved work readable while locking edits through direct domain routes."""
        from app.modules.assessments.enums import AttemptStatus
        from app.modules.assessments.models import Attempt
        from app.modules.speaking.enums import (
            SpeakingExamState,
            SpeakingSectionState,
            SpeakingSessionState,
        )
        from app.modules.speaking.exam_service import SpeakingExamService
        from app.modules.writing.enums import WritingAttemptStatus
        from app.modules.writing.models import WritingAttempt

        for part in parts:
            win = self.windows.get(part.kind)
            if not win or "end" in win:
                continue
            if part.kind == "speaking":
                exam = await SpeakingExamService.get_exam(db, part.activity_id, self.run.user_id)
                if exam.completed_at:
                    self.finish(part.kind, utc(exam.completed_at), "completed")
                    continue
                exam.status = SpeakingExamState.CANCELLED
                for section in exam.sections:
                    if section.status == SpeakingSectionState.ACTIVE:
                        section.status = SpeakingSectionState.EXPIRED
                        section.completed_at = when
                if exam.session:
                    exam.session.status = SpeakingSessionState.CANCELLED
                    exam.session.ended_at = when
            else:
                objective = part.kind == "comprehension"
                model = Attempt if objective else WritingAttempt
                row = await db.get(
                    model, part.activity_id, with_for_update=True, populate_existing=True
                )
                if row.submitted_at:
                    self.finish(part.kind, utc(row.submitted_at), "submitted")
                    continue
                row.status = (
                    AttemptStatus.ABANDONED if objective else WritingAttemptStatus.ABANDONED
                )
            self.finish(part.kind, when, "abandoned")
        await db.flush()

    def projection(self, now):
        left = 0
        deadlines = {}
        for kind, duration in self.data["parts"].items():
            win = self.windows.get(kind)
            if not win:
                left += duration
            elif "end" not in win:
                end = dt.datetime.fromisoformat(win["deadline"])
                deadlines[kind] = end
                if win.get("phase") != "preparation":
                    left += timing.remaining(end, now)
                if kind == "speaking" and "oral:2:active" not in self.data["timeline"]:
                    left += self.data["oral_b"]
        if self.run.closed_at:
            deadlines.clear()
        phase = self.phase(now) if "CO" in self.windows else None
        return {
            "phase": phase[1]
            if phase
            else self.windows.get("speaking", {}).get("phase")
            if "speaking" in deadlines
            else None,
            "phase_expires_at": phase[2] if phase else deadlines.get("speaking"),
            "profile": self.data["profile"],
            "server_time": now,
            "session_hard_deadline_at": self.hard,
            "reservation_expires_at": utc(self.run.reservation_deadline),
            "exam_time_remaining_seconds": 0 if self.run.closed_at else left,
            "elapsed_seconds": max(
                0,
                int(
                    (
                        (utc(self.run.closed_at) or now)
                        - dt.datetime.fromisoformat(self.data["started"])
                    ).total_seconds()
                ),
            ),
            "deadlines": deadlines,
            "outcome": self.data.get("outcome"),
        }


async def recover_elapsed(db, limit=50):
    """Bounded recovery. Use the same locked finalizers as an online reconnect."""
    from app.modules.assessments.enums import AttemptStatus
    from app.modules.assessments.models import Attempt
    from app.modules.assessments.service import AssessmentService
    from app.modules.learning.simulations import owned_run, view_run
    from app.modules.speaking.enums import SpeakingExamState, SpeakingSectionState
    from app.modules.speaking.exam_service import SpeakingExamService
    from app.modules.speaking.models import SpeakingExam, SpeakingSection
    from app.modules.writing.enums import WritingAttemptStatus
    from app.modules.writing.models import WritingAttempt
    from app.modules.writing.service import WritingService

    failures = []

    @asynccontextmanager
    async def independent_transition():
        # One corrupt record must not prevent other learners' deadlines from
        # advancing. Report the failures to Celery after draining this batch.
        try:
            yield
            await db.commit()
        except (AppException, SQLAlchemyError, ValueError, KeyError, RuntimeError) as exc:
            await db.rollback()
            failures.append(exc)

    now = timing.now_utc()
    due = (
        await db.execute(
            select(SimulationRun.id, SimulationRun.user_id)
            .where(SimulationRun.closed_at.is_(None), SimulationRun.next_transition_at <= now)
            .order_by(SimulationRun.next_transition_at, SimulationRun.id)
            .limit(limit)
        )
    ).all()
    for run_id, user_id in due:
        async with independent_transition():
            run = await owned_run(db, user_id, run_id)
            if not run.closed_at and run.next_transition_at and utc(run.next_transition_at) <= now:
                await view_run(db, run)
    attempts = (
        await db.execute(
            select(Attempt.id, Attempt.user_id, Attempt.guest_session_id)
            .where(
                Attempt.status == AttemptStatus.STARTED,
                Attempt.expires_at <= now,
                Attempt.timing_snapshot.is_not(None),
            )
            .order_by(Attempt.expires_at, Attempt.id)
            .limit(limit)
        )
    ).all()
    for aid, uid, gid in attempts:
        async with independent_transition():
            await AssessmentService.get_attempt(db, aid, uid, guest_session_id=gid)
    drafts = (
        await db.execute(
            select(WritingAttempt.id, WritingAttempt.user_id)
            .where(
                WritingAttempt.status == WritingAttemptStatus.DRAFT,
                WritingAttempt.expires_at <= now,
            )
            .order_by(WritingAttempt.expires_at, WritingAttempt.id)
            .limit(limit)
        )
    ).all()
    for aid, uid in drafts:
        async with independent_transition():
            await WritingService.get_attempt(db, aid, uid)
    # Separate the two queries so candidates still preparing cannot crowd out
    # expired active sections. Use the pinned duration, including at equality.
    exams = (
        await db.execute(
            select(SpeakingExam.id, SpeakingExam.student_id)
            .join(SpeakingSection)
            .where(
                SpeakingExam.timing_snapshot.is_not(None),
                SpeakingSection.status == SpeakingSectionState.ACTIVE,
                SpeakingSection.expires_at <= now,
            )
            .order_by(SpeakingSection.expires_at, SpeakingExam.id)
            .limit(limit)
        )
    ).all()
    preparing = await db.execute(
        select(
            SpeakingExam.id,
            SpeakingExam.student_id,
            SpeakingSection.completed_at,
            SpeakingExam.timing_snapshot,
        )
        .join(SpeakingSection)
        .where(
            SpeakingExam.timing_snapshot.is_not(None),
            SpeakingExam.status == SpeakingExamState.SECTION_B_PREPARING,
            SpeakingSection.sequence == 1,
            SpeakingSection.completed_at <= now,
        )
        .order_by(SpeakingSection.completed_at, SpeakingExam.id)
        .limit(limit)
    )
    oral = dict(exams)
    for aid, uid, completed, snapshot in preparing:
        if utc(completed) + dt.timedelta(seconds=snapshot["prep"]) <= now:
            oral[aid] = uid
    for aid, uid in oral.items():
        async with independent_transition():
            await SpeakingExamService.get_exam(db, aid, uid)
    if failures:
        raise ExceptionGroup("Session recovery failed for some records", failures)
    return len(due) + len(attempts) + len(drafts) + len(oral)
