"""Student drill discovery and selection for short practice rounds."""

from sqlalchemy import func, or_, select
from sqlalchemy.orm import selectinload

from app.modules.assessments.models import Skill
from app.modules.assessments.skill_evidence import exercise_document_cluster
from app.modules.billing.learning_access import LearningAccess
from app.modules.learning.assessment_mapping import default_mapping_provider
from app.modules.learning.models import Exercise, ExerciseAttempt, ExerciseSkill, ReadinessProfile


def playable_exercises():
    return (
        select(Exercise)
        .where(
            Exercise.is_published.is_(True),
            Exercise.response_type == "single_choice",
            or_(
                Exercise.domain == "reading",
                (Exercise.domain == "listening") & (func.length(Exercise.media_url) > 0),
            ),
        )
        .options(selectinload(Exercise.skills).selectinload(ExerciseSkill.skill))
    )


def catalog_item(exercise, reason=None):
    return {
        "id": exercise.id,
        "title": exercise.title,
        "modality": exercise.domain,
        "level": exercise.level,
        "skills": [
            {"id": tag.skill_id, "name": tag.skill.name} for tag in exercise.skills if tag.skill
        ],
        "reason": reason,
    }


async def catalog(db, *, q, modality, level, skill_id, page, page_size):
    stmt = playable_exercises()
    if modality:
        stmt = stmt.where(Exercise.domain == modality)
    if level:
        stmt = stmt.where(Exercise.level == level)
    if skill_id:
        stmt = stmt.where(Exercise.skills.any(ExerciseSkill.skill_id == skill_id))
    if q.strip():
        query = q.strip()
        stmt = stmt.where(
            or_(
                Exercise.title.icontains(query, autoescape=True),
                Exercise.prompt.icontains(query, autoescape=True),
                Exercise.skills.any(
                    ExerciseSkill.skill.has(Skill.name.icontains(query, autoescape=True))
                ),
            )
        )
    total = await db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = await db.scalars(
        stmt.order_by(Exercise.title, Exercise.id).offset((page - 1) * page_size).limit(page_size)
    )
    return {
        "items": [catalog_item(row) for row in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


async def catalog_skills(db, *, q, modality, page, page_size):
    exercises = playable_exercises().with_only_columns(Exercise.id)
    if modality:
        exercises = exercises.where(Exercise.domain == modality)
    stmt = select(Skill).where(
        Skill.id.in_(select(ExerciseSkill.skill_id).where(ExerciseSkill.exercise_id.in_(exercises)))
    )
    if q.strip():
        stmt = stmt.where(Skill.name.icontains(q.strip(), autoescape=True))
    total = await db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = await db.scalars(
        stmt.order_by(Skill.name, Skill.id).offset((page - 1) * page_size).limit(page_size)
    )
    return {
        "items": [{"id": skill.id, "name": skill.name} for skill in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


async def priorities(db, user_id, modality=None):
    from app.modules.learning.journey_service import JourneyService

    profile = await LearningAccess.profile(db, user_id)
    target = (profile.target_cefr_level or profile.target_level) if profile else None
    threshold = default_mapping_provider.get_target_threshold(target or "B2")
    projected = await db.scalar(
        select(ReadinessProfile).where(ReadinessProfile.student_id == user_id)
    )
    scoped = (projected.summary_skills or {}).get("_modalities", {}) if projected else {}
    gaps = sorted(
        (skill["estimate"], skill_id)
        for domain, skills in scoped.items()
        if domain in ("reading", "listening") and (not modality or modality == domain)
        for skill_id, skill in skills.items()
        if not skill.get("insufficient_data")
        and skill.get("estimate") is not None
        and skill["estimate"] < threshold
    )
    if gaps:
        return list(dict.fromkeys(skill_id for _, skill_id in gaps))[:8], "observed", None
    baseline = await JourneyService.baseline(db, user_id)
    diagnostic = await JourneyService.reading_diagnostic_summary(db, baseline)
    if diagnostic:
        return (
            [str(skill.skill_id) for skill in diagnostic.practice_priorities],
            "preliminary",
            baseline.score.estimated_level,
        )
    return [], "introductory", None


async def recommended(db, user_id):
    import uuid

    skill_ids, source, _ = await priorities(db, user_id)
    seen = select(ExerciseAttempt.exercise_id).where(ExerciseAttempt.user_id == user_id)
    stmt = playable_exercises()
    ordered = stmt.order_by(Exercise.id.in_(seen), Exercise.difficulty, Exercise.id)
    if skill_ids:
        rows = (
            await db.scalars(
                ordered.where(
                    Exercise.skills.any(
                        ExerciseSkill.skill_id.in_([uuid.UUID(key) for key in skill_ids])
                    )
                ).limit(30)
            )
        ).all()
        result = []
        for row in rows:
            name = next(
                (
                    tag.skill.name
                    for tag in row.skills
                    if tag.skill and str(tag.skill_id) in skill_ids
                ),
                None,
            )
            if name:
                label = (
                    "Piste de votre bilan à confirmer"
                    if source == "preliminary"
                    else "Compétence à renforcer"
                )
                result.append(catalog_item(row, f"{label} · {name}"))
            if len(result) == 3:
                return result
        if result:
            return result
    row = await db.scalar(ordered.limit(1))
    return [catalog_item(row, "Un exercice pour commencer votre pratique")] if row else []


async def quick_cards(db, user_id, count):
    from app.modules.admin.models import ExerciseVersion

    priority_ids, _, level = await priorities(db, user_id, "reading")
    attempts = (
        await db.execute(
            select(ExerciseAttempt.exercise_id, ExerciseVersion)
            .outerjoin(ExerciseVersion, ExerciseAttempt.exercise_version_id == ExerciseVersion.id)
            .where(ExerciseAttempt.user_id == user_id)
        )
    ).all()
    seen_ids = {exercise_id for exercise_id, _ in attempts}
    seen_documents = {exercise_document_cluster(version) for _, version in attempts if version}
    rows = await db.scalars(
        playable_exercises()
        .where(
            Exercise.domain == "reading",
            func.coalesce(Exercise.media_url, "") == "",
            func.length(Exercise.prompt)
            + func.length(func.coalesce(Exercise.passage_text, ""))
            + func.length(func.coalesce(Exercise.instructions, ""))
            <= 480,
        )
        .order_by(
            Exercise.id.in_(
                select(ExerciseAttempt.exercise_id).where(ExerciseAttempt.user_id == user_id)
            ),
            Exercise.difficulty,
            Exercise.id,
        )
        .limit(400)
    )
    candidates = []
    for row in rows:
        text = [row.prompt, row.passage_text or "", row.instructions or ""]
        text.extend(option.get("content", "") for option in row.options_payload)
        if len(row.options_payload) < 2 or sum(len(part.split()) for part in text) > 70:
            continue
        document = exercise_document_cluster(row)
        review = row.id in seen_ids or document in seen_documents
        rank = min(
            (
                priority_ids.index(str(tag.skill_id))
                for tag in row.skills
                if str(tag.skill_id) in priority_ids
            ),
            default=len(priority_ids),
        )
        candidates.append(
            (review, rank, row.level != (level or "A2"), row.difficulty, row.id, document, row)
        )
    selected = []
    documents = set()
    for review, _, _, _, _, document, row in sorted(candidates):
        if document not in documents:
            selected.append((row, review))
            documents.add(document)
        if len(selected) == count:
            break
    return selected
