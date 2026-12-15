"""Adapt saved, server-scored work. Never regrade history or use the learner's goal as evidence."""

import hashlib
import json
import re
import uuid

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.modules.admin.models import ExerciseVersion, WritingTaskVersion
from app.modules.assessments.enums import AttemptStatus
from app.modules.assessments.models import Assessment, Attempt, AttemptScore, Skill
from app.modules.speaking.enums import SpeakingEvaluatorType, SpeakingExamState
from app.modules.speaking.incidents import sensitive
from app.modules.speaking.models import SpeakingEvaluation, SpeakingExam
from app.modules.writing.enums import CorrectionProviderType, WritingCorrectionStatus
from app.modules.writing.models import (
    WritingAttempt,
    WritingCorrection,
    WritingSubmission,
    WritingTask,
)

from .concepts import AREAS, CONCEPTS, VERSION, conditional
from .journey_models import SimulationPart, SimulationRun
from .models import ExerciseAttempt, SkillEvidence
from .profile_models import Observation

BANDS = ("A1", "A2", "B1", "B2", "C1", "C2")
MODES = ("reading", "listening", "writing", "speaking")


def event(uid, source_id, mode, kind, code, section, at, meta, **values):
    key = uuid.uuid5(uid, f"{source_id}/{mode}/{kind}/{code}/{section}")
    return Observation(
        id=key,
        user_id=uid,
        source_id=source_id,
        modality=mode,
        kind=kind,
        code=code,
        section=section,
        observed_at=at,
        data={"version": VERSION, **meta, **values},
    )


def clean(value):
    return "" if sensitive(value) else (value or "")[:240]


def speaking_rows(uid, ev, exam):
    if ev.evaluator_type == SpeakingEvaluatorType.MOCK:
        return
    plan = exam.voice_plan or {} if exam else {}
    mode = plan.get("mode", "legacy")
    at = (exam.completed_at if exam else None) or ev.created_at
    sections = (ev.evidence_snapshot or {}).get("sections", [])
    path = f"/speaking/sessions/{ev.session_id}"
    source = ev.evaluator_type.value
    if not sections or not plan:
        for k in AREAS:
            score = getattr(ev, k, None)
            if score is not None:
                yield event(
                    uid,
                    ev.id,
                    "speaking",
                    "rating",
                    k,
                    "",
                    at,
                    {
                        "independent": False,
                        "material": str(ev.session_id),
                        "activity": str(ev.session_id),
                        "mode": mode,
                        "source": source,
                        "path": path,
                    },
                    score=score,
                    area=k,
                )
        return
    complete = set()
    for part in sections:
        section = part.get("section")
        cfg = plan.get("section_a" if section == "free" else section, {})
        if section not in ("section_a", "section_b", "free"):
            continue
        turns = {t["number"]: t for t in part.get("turns", []) if "number" in t}
        valid = {
            n: t
            for n, t in turns.items()
            if t.get("uncertain") is False and not t.get("assisted") and not t.get("privacy")
        }
        assisted = any(t.get("assisted") for t in turns.values())
        meta = {
            "activity": str(exam.id),
            "material": cfg.get("id"),
            "context": cfg.get("id"),
            "difficulty": cfg.get("difficulty"),
            "level": cfg.get("level"),
            "mode": mode,
            "source": source,
            "path": path,
            "assisted": assisted,
            "coach": bool(cfg.get("coach")),
            "rubric": cfg.get("rubric_version"),
            "form": cfg.get("version"),
            "evaluation": ev.evaluation_version,
        }
        independent = bool(
            cfg.get("id")
            and cfg.get("difficulty")
            and cfg.get("version")
            and cfg.get("profile_version") == VERSION
        )
        ratings = {
            k: r
            for k, r in part.get("ratings", {}).items()
            if k in AREAS
            and r.get("evidence") in valid
            and (
                k not in ("pronunciation", "fluency") or valid[r["evidence"]].get("audio_reviewed")
            )
        }
        if (
            part.get("level") in BANDS
            and len(ratings) >= 4
            and len(valid) >= 2
            and not assisted
            and not cfg.get("coach")
            and independent
        ):
            complete.add(section)
        for area, r in ratings.items():
            yield event(
                uid,
                ev.id,
                "speaking",
                "rating",
                area,
                section,
                at,
                meta,
                independent=independent and not assisted,
                score=r["score"],
                area=area,
                evidence=r["evidence"],
                note=clean(r.get("observation")),
            )
        # Merge multiple observations conservatively. Errors take precedence over a correct use.
        signals = {}
        for s in sorted(part.get("demonstrations", []), key=lambda x: x["result"] == "error"):
            t = valid.get(s["evidence"])
            if (
                t
                and s["concept"] in CONCEPTS
                and s["quote"].strip()
                and s["quote"].casefold() in t["text"].casefold()
                and (
                    CONCEPTS[s["concept"]][0] not in ("fluency", "pronunciation")
                    or t.get("audio_reviewed")
                )
                and (s["result"] == "success" or s.get("correction"))
            ):
                signals[s["concept"]] = s
        for c in part.get("corrections", []):
            if (
                c["evidence"] in valid
                and conditional(c["quote"])
                and c["quote"].casefold() in valid[c["evidence"]]["text"].casefold()
            ):
                signals["si_imparfait"] = {**c, "result": "error"}
        for priority in cfg.get("priorities", []):
            code = priority.get("concept")
            if (
                code in CONCEPTS
                and assisted
                and code not in signals
                and any(
                    t.get("assisted")
                    and t.get("verified_assistance")
                    and priority.get("correction")
                    and priority["correction"].casefold() in t["text"].casefold()
                    for t in turns.values()
                )
            ):
                match = next(
                    t
                    for t in turns.values()
                    if t.get("verified_assistance")
                    and priority["correction"].casefold() in t["text"].casefold()
                )
                signals[code] = {
                    "result": "assisted",
                    "quote": priority["correction"],
                    "evidence": match["number"],
                }
        for code, s in signals.items():
            if sensitive(s["quote"]) or sensitive(s.get("correction")):
                continue
            yield event(
                uid,
                ev.id,
                "speaking",
                "concept",
                code,
                section,
                at,
                meta,
                independent=independent and s["result"] != "assisted",
                assisted=s["result"] == "assisted",
                outcome=s["result"],
                area=CONCEPTS[code][0],
                quote=clean(s["quote"]),
                correction=clean(s.get("correction")),
                evidence=s.get("evidence"),
            )
    if (
        mode == "simulation"
        and exam.status == SpeakingExamState.EVALUATED
        and complete == {"section_a", "section_b"}
        and ev.estimated_level in BANDS
        and plan.get("pair")
    ):
        yield event(
            uid,
            ev.id,
            "speaking",
            "band",
            "cefr",
            "",
            at,
            {
                "material": plan["pair"],
                "activity": str(exam.id),
                "path": path,
                "source": "Simulation orale A + B",
                "independent": True,
            },
            band=ev.estimated_level,
            form=exam.config_version,
            evaluation=ev.evaluation_version,
        )


async def writing_rows(db, uid):
    stmt = (
        select(
            WritingCorrection,
            WritingSubmission,
            WritingAttempt,
            WritingTask,
            SimulationPart,
            WritingTaskVersion,
        )
        .join(WritingSubmission, WritingSubmission.id == WritingCorrection.submission_id)
        .join(WritingAttempt, WritingAttempt.id == WritingSubmission.attempt_id)
        .join(WritingTask, WritingTask.id == WritingAttempt.task_id)
        .outerjoin(SimulationPart, SimulationPart.activity_id == WritingAttempt.id)
        .outerjoin(
            WritingTaskVersion, WritingTaskVersion.id == WritingSubmission.writing_task_version_id
        )
        .where(
            WritingSubmission.user_id == uid,
            WritingAttempt.user_id == uid,
            WritingCorrection.status.in_(
                [WritingCorrectionStatus.SUBMITTED, WritingCorrectionStatus.RETURNED]
            ),
            WritingCorrection.provider != CorrectionProviderType.MOCK,
        )
        .options(selectinload(WritingCorrection.items))
    )
    pairs = {}
    for c, sub, attempt, task, part, form in await db.execute(stmt):
        section = form.task_type if form else task.task_type.value
        version = str(form.id) if form and form.writing_task_id == task.id else ""
        independent = bool(
            version
            and sub.learning_version == VERSION
            and attempt.submitted_at
            and attempt.submitted_at <= attempt.expires_at
        )
        at = sub.submitted_at
        exam = bool(
            part and part.kind == "writing_" + section[-1] and section in ("section_a", "section_b")
        )
        meta = {
            "source": c.provider.value,
            "mode": "simulation" if exam else "writing",
            "activity": str(attempt.id),
            "material": str(task.id),
            "level": form.level if form else None,
            "difficulty": form.level if form else None,
            "rubric": hashlib.sha256(
                json.dumps(form.evaluation_criteria, sort_keys=True).encode()
            ).hexdigest()
            if form
            else None,
            "form": version,
            "independent": independent,
            "assisted": False if independent else None,
            "path": f"/writing/attempts/{attempt.id}/result",
        }
        for k in (
            "grammar",
            "coherence",
            "vocabulary",
            "register",
            "task_completion",
            "syntax",
            "spelling",
        ):
            score = getattr(c, k, None)
            area = "task" if k == "task_completion" else k
            if score is not None:
                yield event(
                    uid, c.id, "writing", "rating", area, section, at, meta, score=score, area=area
                )
        codes = set()
        for item in c.items:
            quote = item.original_text
            code = "si_imparfait" if conditional(quote) else item.category.strip().lower()
            code = {
                "accords": "accord",
                "agreement": "accord",
                "prépositions": "preposition",
                "préposition": "preposition",
                "pronouns": "pronoms",
                "connectors": "connecteurs",
                "register": "registre",
                "pronoun": "pronoms",
                "accord du participe passé": "accord",
            }.get(code, code)
            if (
                code not in CONCEPTS
                or code in codes
                or not quote.strip()
                or quote not in attempt.content
                or quote == item.corrected_text
                or sensitive(quote)
                or sensitive(item.corrected_text)
            ):
                continue
            codes.add(code)
            yield event(
                uid,
                c.id,
                "writing",
                "concept",
                code,
                section,
                at,
                meta,
                outcome="error",
                area=CONCEPTS[code][0],
                quote=clean(quote),
                correction=clean(item.corrected_text),
                evidence=str(item.id),
            )
        # Only count observable uses. A lack of edits alone cannot prove a correct construction.
        use = re.search(
            r"\bsi j[’']avais\b[^.!?]{1,100}\bje (?:pourrais|ferais|serais|voudrais)\b",
            attempt.content or "",
            re.IGNORECASE,
        )
        if (
            use
            and "si_imparfait" not in codes
            and not sensitive(use[0])
            and not any(i.original_text in use[0] or use[0] in i.original_text for i in c.items)
        ):
            yield event(
                uid,
                c.id,
                "writing",
                "concept",
                "si_imparfait",
                section,
                at,
                meta,
                outcome="success",
                area="grammar",
                quote=clean(use[0]),
            )
        if exam and independent and c.estimated_level in BANDS:
            pairs.setdefault(part.simulation_id, {})[section] = (
                c.estimated_level,
                at,
                str(task.id),
                version,
            )
    for run, parts in pairs.items():
        if len(parts) != 2 or not await db.scalar(
            select(SimulationRun.id).where(SimulationRun.id == run, SimulationRun.user_id == uid)
        ):
            continue
        a, b = parts["section_a"], parts["section_b"]
        yield event(
            uid,
            run,
            "writing",
            "band",
            "cefr",
            "",
            max(a[1], b[1]),
            {
                "material": a[2] + "/" + b[2],
                "activity": str(run),
                "source": "Simulation écrite A + B",
                "independent": True,
                "path": f"/simulations/full/{run}",
            },
            band=min(a[0], b[0], key=BANDS.index),
            form=[a[3], b[3]],
        )


async def sources(db, uid, pending=None):
    kinds = {p.source_type for p in pending} if pending else None
    ids = [p.source_id for p in pending] if pending else []
    if not kinds or "assessment" in kinds:
        assessments = (
            select(Attempt, AttemptScore)
            .join(AttemptScore)
            .join(Assessment, Attempt.assessment_id == Assessment.id)
            .where(
                Attempt.user_id == uid,
                Attempt.status == AttemptStatus.SUBMITTED,
                Assessment.is_diagnostic.is_(False),
                AttemptScore.modality_estimates.is_not(None),
            )
        )
        if ids:
            assessments = assessments.where(Attempt.id.in_(ids))
        for a, score in await db.execute(assessments):
            for mode, r in (score.modality_estimates or {}).items():
                if (
                    mode in ("reading", "listening")
                    and r.get("band") in BANDS
                    and r.get("calculation_version")
                    and a.assessment_version_id
                    and a.started_at
                    and a.expires_at
                    and a.submitted_at
                ):
                    yield event(
                        uid,
                        a.id,
                        mode,
                        "band",
                        "cefr",
                        "",
                        a.submitted_at or score.scored_at,
                        {
                            "activity": str(a.id),
                            "material": str(a.assessment_id),
                            "independent": True,
                            "source": "Épreuve calibrée",
                            "path": f"/attempts/{a.id}/results",
                        },
                        band=r["band"],
                        form=str(a.assessment_version_id),
                        rubric=r["calculation_version"],
                    )
    if not kinds or "feedback" in kinds:
        oral = (
            select(SpeakingEvaluation, SpeakingExam)
            .outerjoin(SpeakingExam, SpeakingExam.id == SpeakingEvaluation.exam_id)
            .where(SpeakingEvaluation.student_id == uid)
        )
        if ids:
            oral = oral.where(SpeakingEvaluation.id.in_(ids))
        for ev, exam in await db.execute(oral):
            if not exam or exam.student_id == uid:
                for row in speaking_rows(uid, ev, exam):
                    yield row
        if not kinds or any(p.modality == "writing" for p in pending):
            async for row in writing_rows(db, uid):
                yield row
    if not kinds or kinds & {"assessment", "exercise", "diagnostic"}:
        stmt = (
            select(
                SkillEvidence,
                Skill.name,
                ExerciseAttempt.user_response,
                ExerciseVersion.options_payload,
            )
            .join(Skill, Skill.id == SkillEvidence.skill_id)
            .outerjoin(
                ExerciseAttempt,
                (ExerciseAttempt.id == SkillEvidence.source_id)
                & (ExerciseAttempt.user_id == uid)
                & (SkillEvidence.source_type == "exercise"),
            )
            .outerjoin(ExerciseVersion, ExerciseVersion.id == ExerciseAttempt.exercise_version_id)
            .where(
                SkillEvidence.student_id == uid,
                SkillEvidence.source_type.in_(["exercise", "assessment_item"]),
            )
        )
        if ids:
            stmt = stmt.where(
                (SkillEvidence.source_id.in_(ids))
                | (
                    SkillEvidence.metadata_payload["attempt_id"]
                    .as_string()
                    .in_(list(map(str, ids)))
                )
            )
        for ev, skill_name, answer, options in await db.execute(stmt):
            m = ev.metadata_payload or {}
            mode = m.get("modality")
            if mode not in MODES:
                continue
            material = m.get("document_cluster") or m.get("question_id") or m.get("exercise_id")
            data = {
                "activity": m.get("attempt_id") or str(ev.source_id),
                "material": material,
                "source": ev.source_type,
                "level": m.get("level"),
                "difficulty": m.get("difficulty"),
                "assisted": m.get("assisted"),
                "form": m.get("exercise_version_id") or m.get("form"),
                "taxonomy": str(ev.taxonomy_version_id or ""),
                "evaluation": ev.calculation_version,
                "mode": ev.source_type,
                "skill": str(ev.skill_id),
                "name": m.get("skill_name") or skill_name or "Compétence",
                "area": mode,
                "score": ev.normalized_score,
            }
            data["independent"] = bool(
                material
                and data["form"]
                and m.get("level")
                and m.get("difficulty") is not None
                and m.get("assisted") is False
            )
            result = (
                "success"
                if ev.normalized_score == 100
                else "error"
                if ev.normalized_score == 0
                else "partial"
            )
            if result == "error" and answer and not sensitive(answer) and options:
                data["quote"] = clean(answer)
                data["correction"] = clean(
                    next((opt.get("content") for opt in options if opt.get("is_correct")), None)
                )
            yield event(
                uid, ev.id, mode, "item", str(ev.skill_id), "", ev.observed_at, data, outcome=result
            )
