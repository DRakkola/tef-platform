"""Durable daily plans shared by every student surface."""

from app.modules.learning.journey_service import JourneyService
from app.modules.users.models import User


class DailyPlanService:
    @classmethod
    async def get_daily_plan(cls, db, user_id, budget_override=None):
        user = await db.get(User, user_id)
        return await JourneyService.plan(db, user, budget_override=budget_override)
