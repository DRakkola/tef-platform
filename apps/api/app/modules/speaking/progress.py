"""Free-practice skill history. Only independent, confirmed performance is comparable."""

from collections import Counter
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.modules.auth.dependencies import get_current_user
from app.modules.users.models import User

from .models import SpeakingEvaluation as Evaluation
from .models import SpeakingExam as Exam

router = APIRouter(prefix="/speaking", tags=["Speaking progress"])
Focus = Literal[
    "task",
    "interaction",
    "vocabulary",
    "grammar",
    "fluency",
    "pronunciation",
    "coherence",
    "register",
]
DRILLS = {
    "interaction": "Posez deux questions de suivi à partir de la dernière réponse.",
    "vocabulary": "Décrivez un objet de trois façons sans en donner le nom.",
    "grammar": "Racontez une difficulté au passé puis proposez une solution au conditionnel.",
    "fluency": "Expliquez votre idée deux fois en trente secondes en marquant des pauses entre les idées.",
    "pronunciation": "Enregistrez trois phrases courtes puis vérifiez les liaisons et les syllabes finales.",
    "coherence": "Reliez une opinion, sa cause et un exemple avec deux connecteurs différents.",
    "register": "Adressez la même demande à un ami puis à une responsable.",
    "task": "Résumez votre besoin en une phrase, proposez une action et vérifiez l’accord obtenu.",
}


class Priority(BaseModel):
    area: Focus
    drill: str
    observation: str = ""


class Progress(BaseModel):
    current: dict[str, int]
    baseline: dict[str, int]
    previous: dict[str, int]
    same_task: dict[str, int]
    recurring: list[str]
    priorities: list[Priority]


def compare(ratings, recent, baseline, same):
    scores = {k: r["score"] for k, r in ratings.items() if k in DRILLS}
    gaps = Counter(k for row in [scores, *recent[:4]] for k, v in row.items() if v < 75)
    weak = sorted((k for k in scores if scores[k] < 75), key=lambda k: (-gaps[k], scores[k], k))
    focus = weak[:2] or sorted(scores, key=scores.get)[:1]
    return Progress(
        current=scores,
        baseline=baseline or scores,
        previous=recent[0] if recent else {},
        same_task=same or {},
        recurring=[k for k in weak if gaps[k] >= 2],
        priorities=[
            Priority(area=k, drill=DRILLS[k], observation=ratings[k]["observation"]) for k in focus
        ],
    )


def history(user_id):
    return (
        select(Evaluation.evidence_snapshot["progress"])
        .join(Exam, Exam.id == Evaluation.exam_id)
        .where(
            Evaluation.student_id == user_id,
            Exam.student_id == user_id,
            Exam.voice_plan["mode"].as_string() == "free",
            Evaluation.evidence_snapshot["progress"]["eligible"].as_boolean().is_(True),
        )
        .order_by(Evaluation.created_at.desc(), Evaluation.id.desc())
    )


async def record_progress(db, exam, result):
    snapshot = result["evidence_snapshot"]
    section = snapshot["sections"][0]
    data = exam.voice_plan["section_a"]
    stmt = history(exam.student_id)
    recent = list(await db.scalars(stmt.limit(5)))
    same = await db.scalar(
        stmt.where(Exam.voice_plan["section_a"]["id"].as_string() == data.get("id", "")).limit(1)
    )
    eligible = bool(section["level"] and section["ratings"])
    report = compare(
        section["ratings"] if eligible else {},
        [r["current"] for r in recent],
        recent[0]["baseline"] if recent else {},
        same["current"] if same else {},
    )
    snapshot["progress"] = {**report.model_dump(), "eligible": eligible}
    if eligible:
        result["recommendations"] = [p.drill for p in report.priorities] or result[
            "recommendations"
        ]


@router.get("/progress", response_model=Progress | None)
async def latest_progress(
    db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    row = await db.scalar(history(user.id).limit(1))
    return Progress.model_validate(row) if row else None


async def coach_context(db, user_id, focus):
    row = await db.scalar(history(user_id).limit(1))
    previous = {p["area"]: p for p in row["priorities"]} if row else {}
    targets = focus if focus is not None else list(previous)
    return [
        {
            **previous.get(k, {"area": k, "drill": DRILLS[k]}),
            "initial": row["baseline"].get(k) if row else None,
            "current": row["current"].get(k) if row else None,
            "récurrent": bool(row and k in row["recurring"]),
        }
        for k in dict.fromkeys(targets)
    ]
