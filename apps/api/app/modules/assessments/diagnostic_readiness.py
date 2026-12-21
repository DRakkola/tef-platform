"""Publication checks over the same reading pool used by adaptive delivery."""

from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.assessments.diagnostic_service import DIAGNOSTIC_BANDS, reading_pool_statement
from app.modules.assessments.schemas import AdaptiveDiagnosticConfig


class DiagnosticBankReadiness(BaseModel):
    eligible_questions: int
    questions_by_level: dict[str, int]
    minimum_questions: int
    ready: bool
    blocking_reasons: list[str] = Field(default_factory=list)


async def diagnostic_bank_readiness(
    db: AsyncSession, config: AdaptiveDiagnosticConfig
) -> DiagnosticBankReadiness:
    pool = reading_pool_statement(statuses=("published",)).subquery()
    rows = (
        await db.execute(select(pool.c.target_cefr, func.count()).group_by(pool.c.target_cefr))
    ).all()
    counts = {band: 0 for band in DIAGNOSTIC_BANDS}
    counts.update({str(band): count for band, count in rows})
    total = sum(counts.values())
    reasons = []
    if total < config.min_items:
        reasons.append(
            f"Il faut au moins {config.min_items} questions de lecture admissibles et publiées ; {total} sont disponibles."
        )
    missing = [band for band in ("A2", "B1", "B2") if counts[band] == 0]
    if missing:
        reasons.append(
            "La banque doit couvrir les niveaux A2, B1 et B2. Niveaux manquants : "
            + ", ".join(missing)
            + "."
        )
    return DiagnosticBankReadiness(
        eligible_questions=total,
        questions_by_level=counts,
        minimum_questions=config.min_items,
        ready=not reasons,
        blocking_reasons=reasons,
    )
