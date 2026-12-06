"""Referral prices are owned by the server and shared with the student portal."""

from app.core.config import settings

REFERRAL_REDEMPTION = "referral_redemption"
REWARD = 5
MONTHLY_INVITER_CAP = 20
REWARD_DAYS = 90
RATES = {
    "exercises": (1, 5),
    "mock_tests": (2, 1),
    "ai_writing": (2, 1),
    "ai_speaking": (3, 1),
}


def redemption_available(feature: str) -> bool:
    if feature == "ai_writing":
        return bool(settings.GEMINI_API_KEY and settings.AI_WRITING_ENABLED)
    if feature == "ai_speaking":
        return bool(settings.GEMINI_API_KEY and settings.AI_SPEAKING_ENABLED)
    return feature in RATES
