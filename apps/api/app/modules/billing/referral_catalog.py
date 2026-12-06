"""Referral prices are owned by the server and shared with the student portal."""

from app.core.config import settings

REFERRAL_REDEMPTION = "referral_redemption"
REWARD = 5
MONTHLY_INVITER_CAP = 20
REWARD_DAYS = 90
FULL_MOCK = "full_mock_tests"
FULL_MOCK_COMPONENTS = ("mock_tests", "ai_writing", "ai_speaking")
RATES = {
    "exercises": (1, 5),
    "mock_tests": (2, 1),
    FULL_MOCK: (5, 1),
    "ai_writing": (2, 1),
    "ai_speaking": (3, 1),
}


def redemption_available(feature: str) -> bool:
    if feature == FULL_MOCK:
        return all(redemption_available(component) for component in FULL_MOCK_COMPONENTS)
    if feature == "ai_writing":
        return bool(settings.GEMINI_API_KEY and settings.AI_WRITING_ENABLED)
    if feature == "ai_speaking":
        return bool(settings.GEMINI_API_KEY and settings.AI_SPEAKING_ENABLED)
    return feature in RATES
