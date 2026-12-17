"""Shared, deterministic projections over exam and practice evidence."""

import datetime as dt
import uuid
from collections import defaultdict

from sqlalchemy import select

from app.core.config import settings
from app.modules.billing.learning_access import utc
from app.modules.users.models import StudentProfile, User

from .concepts import AREAS, CONCEPTS, VERSION, lifecycle
from .models import SpacedReviewItem
from .profile_models import Difficulty, Drill, Observation, ProfileSnapshot
from .profile_sources import BANDS, MODES, sources


def active():
    return settings.LEARNING_PROFILE_MODE == "active"


def assessment_band(score):
    """A mixed form has no single proficiency level. Keep the original score untouched."""
    if not score or not active():
        return score.estimated_level if score else None
    bands = score.modality_estimates or {}
    if len(bands) != 1:
        return None
    result = next(iter(bands.values()))
    return (
        result["band"]
        if result.get("band") in BANDS and result.get("calculation_version")
        else None
    )


def comparable(row):
    d = row.data
    return (
        row.modality,
        row.section,
        row.code,
        *(
            d.get(k)
            for k in (
                "difficulty",
                "level",
                "mode",
                "coach",
                "source",
                "taxonomy",
                "rubric",
                "evaluation",
                "version",
            )
        ),
    )


def performance(rows, now):
    """Use one independent demonstration per material in a comparable series."""
    curves = defaultdict(list)
    seen = set()
    by_area = defaultdict(list)
    for r in rows:
        d = r.data
        if "score" not in d:
            continue
        if d.get("independent") and d.get("material"):
            identity = (r.code, r.section, d["material"])
            if identity in seen:
                continue
            seen.add(identity)
            curves[comparable(r)].append(r)
        elif d.get("assisted") is not True:
            continue
        age = max(0, (now - utc(r.observed_at)).total_seconds() / 86400)
        weight = 2 ** (-age / 45) * (0.5 if d.get("assisted") else 1)
        by_area[r.code].append((d["score"], weight, r))
    results = []
    for code, items in by_area.items():
        last = items[-1][2]
        series = curves[comparable(last)]
        scores = [r.data["score"] for r in series]
        total = sum(w for _, w, _ in items)
        if not total:
            continue
        results.append(
            {
                "code": code,
                "label": last.data.get("name")
                or AREAS.get(
                    code, {"syntax": "Syntaxe", "spelling": "Orthographe"}.get(code, code)
                ),
                "mastery": round(sum(s * w for s, w, _ in items) / total, 1),
                "observations": len(scores),
                "guided": sum(bool(r.data.get("assisted")) for _, _, r in items),
                "baseline": scores[0] if scores else None,
                "previous": scores[-2] if len(scores) > 1 else None,
                "current": scores[-1] if scores else None,
                "at": utc(last.observed_at),
            }
        )
    return sorted(results, key=lambda v: v["mastery"])


async def profile(db, uid, now=None):
    now = now or dt.datetime.now(dt.UTC)
    owner = await db.scalar(select(StudentProfile).where(StudentProfile.user_id == uid))
    target = (owner.target_cefr_level or owner.target_level) if owner else "B2"
    snapshot = await db.get(ProfileSnapshot, uid)
    grouped = defaultdict(list)
    q = (
        select(Observation)
        .where(Observation.user_id == uid, Observation.kind == "band")
        .order_by(Observation.observed_at, Observation.id)
    )
    for r in await db.scalars(q):
        grouped[r.modality].append(r)
    modalities = []
    for mode in MODES:
        rows = grouped[mode]
        seen = set()
        exams = []
        for row in rows:
            if (
                row.kind != "band"
                or not row.data.get("independent")
                or row.data["material"] in seen
            ):
                continue
            seen.add(row.data["material"])
            exams.append(
                {
                    "band": row.data["band"],
                    "recorded_at": utc(row.observed_at),
                    "source": row.data["source"],
                    "path": row.data["path"],
                }
            )
        current = exams[-1] if exams else None
        days = max(0, (now - current["recorded_at"]).days) if current else 0
        confidence = (
            "insufficient"
            if not current
            else "stale"
            if days >= 90
            else "limited"
            if days >= 45 or len(exams) < 2 or exams[-2]["band"] != current["band"]
            else "consistent"
        )
        gap = (
            max(0, BANDS.index(target) - BANDS.index(current["band"]))
            if current and target in BANDS
            else None
        )
        ready = (
            "unknown"
            if gap is None
            else "reassess"
            if days >= 90
            else "developing"
            if gap
            else "consistent"
            if confidence == "consistent"
            else "confirm"
        )
        modalities.append(
            {
                "modality": mode,
                "target": target,
                "confidence": confidence,
                "readiness": ready,
                "gap": gap,
                "volume": len(exams),
                "baseline": exams[0] if exams else None,
                "previous": exams[-2] if len(exams) > 1 else None,
                "current": current,
                "skills": snapshot.skills.get(mode, []) if snapshot else [],
            }
        )
    return {
        "version": VERSION,
        "modalities": modalities,
        "target": target,
        "nclc_target": owner.target_nclc_level if owner else None,
        "assessed": sum(bool(m["current"]) for m in modalities),
        "ready": sum(m["readiness"] == "consistent" for m in modalities),
    }


def key_for(uid, mode, code):
    return uuid.uuid5(uid, f"{mode}/{code}")


def snapshot_skills(rows, now):
    """Bounded mastery view shared by projection and read-only verification."""
    skills = {}
    for modality in MODES:
        skill_rows = performance(
            [row for row in rows if row.modality == modality and row.kind in ("rating", "item")],
            now,
        )
        skills[modality] = [{**r, "at": r["at"].isoformat()} for r in skill_rows[:20]]
    return skills


async def consolidate(db, uid):
    now = dt.datetime.now(dt.UTC)
    rows = list(
        await db.scalars(
            select(Observation)
            .where(Observation.user_id == uid, Observation.kind != "band")
            .order_by(Observation.observed_at, Observation.id)
        )
    )
    groups = defaultdict(list)
    for r in rows:
        groups[r.modality, r.code].append(r)
    # All mastery weights decay at the same rate. Their normalized mean only
    # changes when new evidence arrives, so compute it once in the worker.
    refresh = None
    skills = snapshot_skills(rows, now)
    candidates = []
    state_profile = await profile(db, uid, now)
    gaps = {m["modality"]: m["gap"] for m in state_profile["modalities"]}
    for (mode, code), group in groups.items():
        last = group[-1]
        if last.kind == "rating":
            rates = [r for r in group if r.data["independent"]]
            if not rates:
                continue
            last = rates[-1]
            if last.data["score"] >= 75:
                continue
            peers = {r.data["material"]: r for r in rates if comparable(r) == comparable(last)}
            recurring = sum(r.data["score"] < 75 for r in list(peers.values())[-5:]) >= 2
            reason = (
                "Difficulté répétée"
                if recurring
                else "Compétence à vérifier"
                if len(peers) < 2
                else "Point à renforcer"
            )
            candidates.append((0 if recurring else 1 if len(peers) < 2 else 3, last, reason, None))
            continue
        result = lifecycle([r for r in group if r.data["outcome"] != "partial"])
        if not result:
            continue
        state, due, data = result
        area = last.data["area"]
        name = CONCEPTS[code][1] if code in CONCEPTS else last.data["name"]
        data.update(name=name, area=area, skill=last.data.get("skill"))
        did = key_for(uid, mode, code)
        await db.merge(
            Difficulty(
                id=did,
                user_id=uid,
                modality=mode,
                code=code,
                state=state,
                next_review_at=due,
                data=data,
            )
        )
        skill = data["skill"]
        if not skill and code in CONCEPTS:
            from .evaluation_mapper import EvaluationSkillMapper

            mapped_skills = await EvaluationSkillMapper.resolve_canonical_skills_for_criterion(
                db, mode, area, strict=True
            )
            skill = str(mapped_skills[0].id) if mapped_skills else None
        if skill:
            data["skill"] = skill
            await db.merge(
                SpacedReviewItem(
                    id=uuid.uuid5(did, "review"),
                    user_id=uid,
                    entity_type="concept",
                    entity_id=did,
                    skill_id=uuid.UUID(skill),
                    next_review_at=due,
                    review_interval_days=data["interval"],
                    review_count=data["successes"],
                )
            )
        if due > now and (not refresh or due < refresh):
            refresh = due
        if state == "retained" and due > now:
            continue
        rank = (
            0
            if state in ("recurring", "reopened")
            else 2
            if due <= now
            else 3
            if state == "detected"
            else 4
        )
        trigger = next(r for r in group if str(r.id) == data["trigger"])
        candidates.append(
            (
                rank,
                trigger,
                [
                    "Difficulté récurrente",
                    "À vérifier",
                    "Révision espacée",
                    "Erreur observée",
                    "À consolider",
                ][rank],
                data,
            )
        )
    existing = list(await db.scalars(select(Drill).where(Drill.user_id == uid)))
    by_id = {d.id: d for d in existing}
    for drill in existing:
        drill.active = False
        if drill.completed_at and not drill.outcome:
            tests = groups[drill.modality, drill.code]
            used = set()
            original = next((x for x in tests if x.id == drill.trigger_id), None)
            for test in tests:
                d = test.data
                if not d["independent"] or d["material"] in used:
                    continue
                used.add(d["material"])
                if (
                    utc(test.observed_at) <= utc(drill.completed_at)
                    or not original
                    or comparable(test) != comparable(original)
                    or d.get("outcome") == "partial"
                ):
                    continue
                drill.outcome = {
                    "at": utc(test.observed_at).isoformat(),
                    "source": str(test.source_id),
                    "result": d.get("outcome") or ("success" if d["score"] >= 75 else "error"),
                }
                break
    from app.modules.speaking.progress import DRILLS

    chosen = set()
    for rank, r, reason, data in sorted(
        candidates,
        key=lambda x: (
            x[0],
            gaps[x[1].modality] == 0,
            x[1].kind == "rating",
            x[1].data.get("mode") != "simulation",
            -utc(x[1].observed_at).timestamp(),
            x[1].code,
        ),
    ):
        area = r.data["area"]
        name = (data or {}).get("name") or AREAS.get(
            area, {"syntax": "Syntaxe", "spelling": "Orthographe"}.get(area, area)
        )
        area_key = (r.modality, area if r.kind != "item" else r.code)
        if area_key in chosen:
            continue
        did = uuid.uuid5(r.id, "drill")
        drill = by_id.get(did)
        if drill and drill.completed_at:
            continue
        if not drill:
            drill = Drill(id=did, user_id=uid, modality=r.modality, code=r.code, trigger_id=r.id)
            db.add(drill)
        instruction = (
            CONCEPTS[r.code][2]
            if r.code in CONCEPTS
            else DRILLS.get(
                area, "Travaillez ce point sur un document inédit et justifiez votre réponse."
            )
        )
        drill.data = {
            "area": area,
            "reason": reason,
            "name": name,
            "drill": instruction,
            "rank": rank,
            "observation": r.data.get("note", ""),
            "skill": (data or {}).get("skill") or r.data.get("skill"),
        }
        drill.active = True
        chosen.add(area_key)
        if len(chosen) == 2:
            break
    await db.merge(ProfileSnapshot(id=uid, user_id=uid, skills=skills, refresh_at=refresh))
    await db.flush()


async def refresh_due(db):
    """Pick up review deadlines and drill completions, even for inactive learners."""
    if settings.LEARNING_PROFILE_MODE == "off":
        return
    due = await db.scalars(
        select(ProfileSnapshot.user_id)
        .where(ProfileSnapshot.refresh_at <= dt.datetime.now(dt.UTC))
        .order_by(ProfileSnapshot.refresh_at)
        .limit(25)
    )
    for uid in list(due):
        if await db.scalar(
            select(User.is_active).where(User.id == uid).with_for_update(skip_locked=True)
        ):
            await consolidate(db, uid)
        await db.commit()


async def project(db, uid, pending=None):
    if not await db.scalar(select(User.is_active).where(User.id == uid).with_for_update()):
        return
    seen = set()
    async for row in sources(db, uid, pending):
        if row.id in seen:
            continue
        seen.add(row.id)
        await db.merge(row)
    await db.flush()
    await consolidate(db, uid)


async def priorities(db, uid):
    rows = await db.scalars(
        select(Drill).where(
            Drill.user_id == uid, Drill.active.is_(True), Drill.completed_at.is_(None)
        )
    )
    return sorted(rows, key=lambda r: (r.data["rank"], str(r.id)))[:2]


async def oral_priorities(db, uid, focus=None):
    from app.modules.speaking.progress import DRILLS

    rows = list(
        await db.scalars(
            select(Difficulty)
            .where(Difficulty.user_id == uid, Difficulty.modality.in_(["writing", "speaking"]))
            .order_by(Difficulty.next_review_at)
        )
    )
    now = dt.datetime.now(dt.UTC)
    choices = {}

    def offer(area, item):
        if area in DRILLS:
            choices.setdefault(area, item)

    for row in sorted(
        rows,
        key=lambda x: (
            x.state not in {"reopened", "recurring"},
            utc(x.next_review_at) > now,
            x.modality != "speaking",
        ),
    ):
        data = row.data
        if row.code not in CONCEPTS or (
            row.modality == "writing"
            and data["area"] not in {"grammar", "vocabulary", "coherence", "register"}
        ):
            continue
        if row.state == "retained" and utc(row.next_review_at) > now:
            continue
        offer(
            data["area"],
            {
                "area": data["area"],
                "concept": row.code,
                "observation": data["name"],
                "drill": CONCEPTS[row.code][2],
                "quote": data["quote"],
                "correction": data["correction"],
                "state": row.state,
                "successes": data["successes"],
                "assisted": data["assisted"],
                "source": row.modality,
                "due": utc(row.next_review_at) <= now,
            },
        )
    for d in await priorities(db, uid):
        if d.modality == "speaking":
            offer(d.data["area"], d.data)
    # Earlier writing corrections with unknown assistance can inform practice,
    # never establish oral mastery or an independent observation.
    writing = await db.scalars(
        select(Observation)
        .where(
            Observation.user_id == uid,
            Observation.modality == "writing",
            Observation.kind == "concept",
        )
        .order_by(Observation.observed_at.desc())
        .limit(12)
    )
    for w in writing:
        if (
            w.data.get("independent")
            or w.data.get("outcome") != "error"
            or w.code not in CONCEPTS
            or w.data["area"] not in {"grammar", "vocabulary", "register", "coherence"}
        ):
            continue
        if any(r.code == w.code for r in rows):
            continue
        offer(
            w.data["area"],
            {
                "area": w.data["area"],
                "concept": w.code,
                "drill": CONCEPTS[w.code][2],
                "observation": "À vérifier à l’oral · " + CONCEPTS[w.code][1],
                "source": "writing",
                "quote": w.data["quote"],
                "correction": w.data["correction"],
            },
        )
    levels = (await profile(db, uid))["modalities"][-1]["skills"]
    for s in levels:
        area = s["code"]
        if area not in DRILLS:
            continue
        if s["mastery"] < 75:
            offer(area, {"area": area, "observation": s["label"], "drill": DRILLS[area]})
        if area in choices:
            choices[area] = {**choices[area], "initial": s["baseline"], "current": s["current"]}
    return [
        choices.get(key, {"area": key, "drill": DRILLS[key]})
        for key in dict.fromkeys(focus if focus is not None else choices)
        if key in DRILLS
    ][:2]
