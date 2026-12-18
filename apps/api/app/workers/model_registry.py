"""Register ORM domains in standalone workers without importing HTTP routers."""

from importlib import import_module

from sqlalchemy.orm import configure_mappers

MODEL_MODULES = (
    "admin.models",
    "admin.ai_sandbox_models",
    "admin.beta_models",
    "admin.exercise_import_models",
    "admin.listening_models",
    "admin.speaking_config_models",
    "admin.speaking_scenario_models",
    "analytics.models",
    "assessments.models",
    "assessments.bank_models",
    "auth.models",
    "billing.models",
    "costs.models",
    "billing.learning_access_models",
    "learning.models",
    "learning.profile_models",
    "learning.journey_models",
    "learning.readiness_models",
    "notifications.models",
    "practice_pool.models",
    "speaking.models",
    "teachers.models",
    "users.models",
    "writing.models",
)


def register_domain_models() -> None:
    for name in MODEL_MODULES:
        import_module(f"app.modules.{name}")
    configure_mappers()
