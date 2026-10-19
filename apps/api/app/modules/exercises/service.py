"""Service layer proxying exercise execution to LearningService."""

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.learning.enums import SkillCategory, SkillDomain
from app.modules.learning.schemas import ExerciseAttemptRequest
from app.modules.learning.service import LearningService
from app.modules.users.models import User


class ExerciseService:
    """Service handling exercise operations."""

    @staticmethod
    async def list_exercises(
        db: AsyncSession,
        domain: SkillDomain | None = None,
        category: SkillCategory | None = None,
        skill_id: uuid.UUID | None = None,
        level: str | None = None,
    ) -> list[Any]:
        return await LearningService.list_exercises(
            db=db,
            domain=domain,
            category=category,
            skill_id=skill_id,
            level=level,
        )

    @staticmethod
    async def get_exercise(db: AsyncSession, exercise_id: uuid.UUID) -> Any:
        return await LearningService.get_exercise_for_practice(db=db, exercise_id=exercise_id)

    @staticmethod
    async def attempt_exercise(
        db: AsyncSession,
        exercise_id: uuid.UUID,
        user: User,
        payload: ExerciseAttemptRequest,
        idempotency_key: str | None = None,
    ) -> Any:
        return await LearningService.submit_exercise_attempt(
            db=db,
            exercise_id=exercise_id,
            user_id=user.id,
            req=payload,
            idempotency_key=idempotency_key or payload.idempotency_key,
        )

    @staticmethod
    async def get_exercise_attempts(
        db: AsyncSession,
        exercise_id: uuid.UUID,
        user: User,
    ) -> list[Any]:
        return await LearningService.get_exercise_attempts(
            db=db,
            exercise_id=exercise_id,
            user_id=user.id,
        )

    @staticmethod
    async def get_exercise_attempt(
        db: AsyncSession,
        attempt_id: uuid.UUID,
        user: User,
    ) -> Any:
        return await LearningService.get_exercise_attempt(
            db=db,
            attempt_id=attempt_id,
            user_id=user.id,
        )
