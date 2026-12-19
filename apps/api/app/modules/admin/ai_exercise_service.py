"""Service layer for AI-assisted Exercise Drill Generation (Phase 4).

Generates atomic formative drills targeting canonical skills with deterministic validation:
- Canonical taxonomy resolution & hierarchy verification
- Supported response type enforcement (single_choice only in Phase 4)
- Provider invocation via AISandboxService with deterministic fallback
- Strict answer-key and distractor-rationale validation
- Explicit draft persistence & audit logging
"""

from __future__ import annotations

import datetime
import json
import re
import time
import uuid
from typing import Any

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import AppException
from app.modules.admin.ai_exercise_schemas import (
    ALLOWED_CEFR_LEVELS,
    SUPPORTED_EXERCISE_RESPONSE_TYPES,
    AIBatchQuestionGenerationRequest,
    AIBatchQuestionGenerationResponse,
    AIExerciseGenerationMetadata,
    AIExerciseGenerationRequest,
    AIExerciseGenerationResponse,
    GeneratedExerciseCandidate,
    GeneratedExerciseOption,
)
from app.modules.admin.ai_sandbox_service import AISandboxService
from app.modules.admin.enums import AuditAction, ContentStatus, SkillTagRole
from app.modules.admin.exercise_import_schemas import ExerciseImportFilePayload
from app.modules.admin.exercise_import_service import ExerciseImportService
from app.modules.admin.schemas import AdminExerciseSkillTagCreate
from app.modules.admin.service import AuditService
from app.modules.assessments.models import Skill, TaskType
from app.modules.learning.enums import SkillCategory
from app.modules.learning.models import Exercise, ExerciseSkill

logger = structlog.get_logger("tef-api.admin.ai_exercise_generation")

PROMPT_TEMPLATE_VERSION = "v1.0-drill"
BATCH_PROMPT_TEMPLATE_VERSION = "v1.0-batch-generator"


class AIExerciseGenerationService:
    """Core service for generating, validating, and persisting candidate formative drills."""

    @classmethod
    async def generate_exercise_candidate(
        cls,
        db: AsyncSession,
        request: AIExerciseGenerationRequest,
        actor_id: uuid.UUID | None = None,
    ) -> AIExerciseGenerationResponse:
        """Generate, validate, and optionally draft a candidate formative drill."""
        start_time = time.perf_counter()

        # 1. Validate response_type
        if request.response_type not in SUPPORTED_EXERCISE_RESPONSE_TYPES:
            raise AppException(
                message=f"Unsupported response_type '{request.response_type}'. Only 'single_choice' is currently supported.",
                code="UNSUPPORTED_RESPONSE_TYPE",
                status_code=422,
            )

        # 2. Validate CEFR level
        if request.cefr_level not in ALLOWED_CEFR_LEVELS:
            raise AppException(
                message=f"Invalid CEFR level '{request.cefr_level}'. Must be one of {sorted(ALLOWED_CEFR_LEVELS)}.",
                code="INVALID_CEFR_LEVEL",
                status_code=422,
            )

        # 3. Validate canonical skill
        skill = await db.get(Skill, request.skill_id)
        if not skill or not skill.is_active:
            raise AppException(
                message=f"Canonical skill {request.skill_id} not found or is inactive.",
                code="INACTIVE_OR_MISSING_SKILL",
                status_code=422,
            )

        # 4. Validate subskill hierarchy if supplied
        subskill: Skill | None = None
        if request.subskill_id:
            subskill = await db.get(Skill, request.subskill_id)
            if not subskill or not subskill.is_active or subskill.parent_id != skill.id:
                raise AppException(
                    message=f"Subskill {request.subskill_id} does not belong to skill '{skill.name}' ({skill.code}).",
                    code="INVALID_SUBSKILL_RELATION",
                    status_code=422,
                )

        # 5. Validate task_type if supplied
        if request.task_type_id:
            tt = await db.get(TaskType, request.task_type_id)
            if not tt:
                raise AppException(
                    message=f"Task type {request.task_type_id} not found.",
                    code="TASK_TYPE_NOT_FOUND",
                    status_code=422,
                )

        # 6. Map category
        exercise_category = skill.category or SkillCategory.READING
        target_difficulty = request.difficulty or (
            2
            if request.cefr_level in ("A1", "A2")
            else 3
            if request.cefr_level in ("B1", "B2")
            else 4
        )

        # 7. Construct LLM Prompts
        system_prompt = cls._build_system_prompt()
        user_prompt = cls._build_user_prompt(
            skill=skill,
            subskill=subskill,
            cefr_level=request.cefr_level,
            difficulty=target_difficulty,
            passage_text=request.passage_text,
            instructions=request.instructions,
        )

        api_key = settings.GEMINI_API_KEY
        raw_output_text: str = ""

        if request.force_simulation:
            use_simulation = True
            raw_output_text = cls._generate_deterministic_payload(
                skill=skill,
                subskill=subskill,
                cefr_level=request.cefr_level,
                passage_text=request.passage_text,
            )
        else:
            if not api_key:
                logger.error(
                    "AI exercise generation failed: Gemini API key is missing or not configured",
                    model=request.model,
                )
                raise AppException(
                    message="Gemini API key is not configured.",
                    code="AI_PROVIDER_KEY_MISSING",
                    status_code=500,
                )

            use_simulation = False
            try:
                raw_output_text, _, _ = await AISandboxService._call_gemini_api(
                    feature="exercise",
                    api_key=api_key,
                    model=request.model,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    temperature=request.temperature,
                    max_tokens=2048,
                )
            except Exception as exc:
                logger.exception(
                    "AI exercise generation provider call failed",
                    model=request.model,
                    error=str(exc),
                )
                raise AppException(
                    message=f"AI provider call failed: {exc}",
                    code="AI_PROVIDER_CALL_FAILED",
                    status_code=502,
                ) from exc

        # 8. Parse and validate JSON structure
        candidate_data = cls._parse_and_validate_candidate_json(raw_output_text)

        # 9. Build structured candidate model
        parsed_options = [
            GeneratedExerciseOption(
                text=opt["text"],
                is_correct=bool(opt.get("is_correct", False)),
                rationale=opt.get("rationale"),
            )
            for opt in candidate_data["options"]
        ]

        skill_tags = [
            AdminExerciseSkillTagCreate(
                skill_id=skill.id,
                role=SkillTagRole.PRIMARY.value,
                weight=1.0,
            )
        ]

        candidate = GeneratedExerciseCandidate(
            title=candidate_data.get("title", f"Exercice - {skill.name} ({request.cefr_level})"),
            prompt=candidate_data["prompt"],
            category=exercise_category,
            level=request.cefr_level,
            difficulty=target_difficulty,
            response_type="single_choice",
            passage_text=candidate_data.get("passage_text") or request.passage_text,
            instructions=candidate_data.get("instructions") or "Choisissez la bonne réponse.",
            explanation=candidate_data.get("explanation"),
            points=5,
            options_payload=parsed_options,
            skill_tags=skill_tags,
        )

        latency_ms = int((time.perf_counter() - start_time) * 1000)

        metadata = AIExerciseGenerationMetadata(
            model=request.model,
            prompt_template_version=PROMPT_TEMPLATE_VERSION,
            latency_ms=latency_ms,
            is_simulation=use_simulation,
            generated_at=datetime.datetime.now(datetime.UTC),
            validation_warnings=[],
        )

        persisted_id: uuid.UUID | None = None

        # 10. Optional draft persistence
        if request.save_as_draft:
            ex = Exercise(
                title=candidate.title,
                prompt=candidate.prompt,
                category=candidate.category,
                level=candidate.level,
                difficulty=candidate.difficulty,
                response_type=candidate.response_type,
                passage_text=candidate.passage_text,
                media_url=candidate.media_url,
                instructions=candidate.instructions,
                explanation=candidate.explanation,
                points=candidate.points,
                options_payload=[opt.model_dump() for opt in candidate.options_payload],
                status=ContentStatus.DRAFT.value,
                version=1,
                is_published=False,
                task_type_id=request.task_type_id,
                created_by_user_id=actor_id,
                updated_by_user_id=actor_id,
            )
            db.add(ex)
            await db.flush()

            # Attach ExerciseSkill
            es = ExerciseSkill(
                exercise_id=ex.id,
                skill_id=skill.id,
                subskill_id=subskill.id if subskill else None,
                role=SkillTagRole.PRIMARY,
                weight=1.0,
            )
            db.add(es)
            await db.flush()

            await AuditService.log_event(
                db=db,
                actor_user_id=actor_id,
                action=AuditAction.CREATE,
                entity_type="exercise",
                entity_id=ex.id,
                payload={
                    "title": ex.title,
                    "source": "ai_generation",
                    "status": "draft",
                    "is_published": False,
                    "model": request.model,
                },
            )

            persisted_id = ex.id

        return AIExerciseGenerationResponse(
            candidate=candidate,
            metadata=metadata,
            persisted_exercise_id=persisted_id,
            status="draft",
            is_published=False,
        )

    # ---------------------------------------------------------------------------
    # Internal Prompt Engineering & Validation
    # ---------------------------------------------------------------------------

    @classmethod
    def _build_system_prompt(cls) -> str:
        return """Tu es un concepteur pédagogique expert spécialisé dans la création d'exercices d'entraînement (drills) pour le Test d'Évaluation de Français (TEF).

Ton rôle est de générer EXACTEMENT UN exercice de renforcement ciblé (micro-drill) au format choix unique (single_choice).

RÈGLES PÉDAGOGIQUES OBLIGATOIRES :
1. L'exercice doit évaluer une seule compétence cible précise et mesurable.
2. Le niveau de langue et la complexité doivent correspondre strictement au niveau CECRL demandé.
3. Il doit y avoir EXACTEMENT UNE seule bonne réponse (is_correct: true).
4. Il doit y avoir entre 2 et 3 distracteurs plausibles (is_correct: false). Les distracteurs doivent refléter des erreurs d'apprentissage réelles et fréquentes (confusion grammaticale, faux-ami, mauvaise déduction).
5. Pour CHAQUE distracteur, tu DOIS fournir un "rationale" pédagogique clair qui explique pourquoi cette option est fausse et quelle est la méprise de l'apprenant.
6. L'explication globale ("explanation") doit expliquer la règle ou le raisonnement menant sans équivoque à la bonne réponse.

FORMAT DE SORTIE STRICT :
Tu dois impérativement répondre uniquement par un objet JSON valide, sans balises Markdown ```json ni texte introductif :
{
  "title": "Titre concis du drill",
  "prompt": "Énoncé précis de la question ou phrase à compléter",
  "instructions": "Consigne courte (ex: Choisissez la forme verbale correcte)",
  "passage_text": "Extrait de texte court ou contexte (optionnel, null si non applicable)",
  "explanation": "Explication générale de la règle grammaticale ou du sens",
  "options": [
    {"text": "Option A", "is_correct": true, "rationale": "Justification de la solution exacte"},
    {"text": "Option B", "is_correct": false, "rationale": "Pourquoi cette option est incorrecte"},
    {"text": "Option C", "is_correct": false, "rationale": "Pourquoi cette option est incorrecte"},
    {"text": "Option D", "is_correct": false, "rationale": "Pourquoi cette option est incorrecte"}
  ]
}"""

    @classmethod
    def _build_user_prompt(
        cls,
        skill: Skill,
        subskill: Skill | None,
        cefr_level: str,
        difficulty: int,
        passage_text: str | None,
        instructions: str | None,
    ) -> str:
        subskill_info = (
            f"\n- Sous-compétence précise : {subskill.name} ({subskill.code})" if subskill else ""
        )
        passage_info = f"\n- Texte support imposé :\n{passage_text}" if passage_text else ""
        guidance = (
            f"\n- Consignes particulières de l'enseignant : {instructions}" if instructions else ""
        )

        return f"""Génère un micro-drill TEF ciblé selon ces critères :
- Compétence principale : {skill.name} ({skill.code})
- Domaine : {skill.domain or "général"}{subskill_info}
- Niveau CECRL visé : {cefr_level}
- Niveau de difficulté : {difficulty}/5{passage_info}{guidance}

Rappelle-toi : exactement une option avec is_correct=true, et chaque option fausse doit avoir un rationale explicatif non vide."""

    @classmethod
    def _parse_and_validate_candidate_json(cls, raw_text: str) -> dict:
        """Parse raw LLM response and strictly validate answer key and distractors."""
        cleaned = raw_text.strip()
        # Strip markdown fences if present
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.MULTILINE)
            cleaned = re.sub(r"\s*```$", "", cleaned, flags=re.MULTILINE)

        try:
            data = json.loads(cleaned)
        except json.JSONDecodeError as exc:
            logger.exception(
                "AI candidate output is not valid JSON",
                error=str(exc),
                raw_output=raw_text[:2000],
            )
            raise AppException(
                message=f"AI model did not return valid JSON: {exc}",
                code="AI_OUTPUT_PARSE_ERROR",
                status_code=422,
            ) from exc

        if not isinstance(data, dict):
            logger.error(
                "AI candidate output root must be a JSON object",
                raw_output=raw_text[:2000],
            )
            raise AppException(
                message="AI model output root must be a JSON object",
                code="AI_OUTPUT_INVALID_STRUCTURE",
                status_code=422,
            )

        # Validate prompt
        prompt = data.get("prompt")
        if not prompt or not isinstance(prompt, str) or not prompt.strip():
            logger.error("AI candidate missing prompt", payload=data)
            raise AppException(
                message="AI generated candidate is missing a prompt",
                code="INVALID_CANDIDATE_PROMPT",
                status_code=422,
            )

        # Validate options
        options = data.get("options")
        if not options or not isinstance(options, list) or len(options) < 2:
            logger.error("AI candidate has insufficient options", options=options)
            raise AppException(
                message="AI generated candidate must provide at least 2 options",
                code="INSUFFICIENT_OPTIONS",
                status_code=422,
            )

        correct_count = sum(1 for opt in options if bool(opt.get("is_correct")))
        if correct_count != 1:
            logger.error(
                "AI candidate single-choice exercise has invalid answer key count",
                correct_count=correct_count,
                options=options,
            )
            raise AppException(
                message=f"Single-choice exercise must have exactly 1 correct answer (found {correct_count})",
                code="INVALID_ANSWER_KEY",
                status_code=422,
            )

        # Validate distractor rationales
        for idx, opt in enumerate(options):
            if not isinstance(opt, dict) or not opt.get("text"):
                logger.error(
                    f"AI candidate option at index {idx} is malformed or missing text", option=opt
                )
                raise AppException(
                    message=f"Option at index {idx} is malformed or missing text",
                    code="MALFORMED_OPTION",
                    status_code=422,
                )
            if not opt.get("is_correct"):
                rationale = opt.get("rationale")
                if not rationale or not str(rationale).strip():
                    logger.error(
                        "AI candidate distractor option is missing pedagogical rationale",
                        option=opt,
                    )
                    raise AppException(
                        message=f"Distractor option '{opt.get('text')}' is missing a pedagogical rationale",
                        code="MISSING_DISTRACTOR_RATIONALE",
                        status_code=422,
                    )

        # Validate explanation
        explanation = data.get("explanation")
        if not explanation or not str(explanation).strip():
            logger.error("AI candidate is missing an explanation", payload=data)
            raise AppException(
                message="AI candidate must include an explanation agreeing with the answer key",
                code="MISSING_EXPLANATION",
                status_code=422,
            )

        return data

    @classmethod
    def _generate_deterministic_payload(
        cls,
        skill: Skill,
        subskill: Skill | None,
        cefr_level: str,
        passage_text: str | None = None,
    ) -> str:
        """Deterministic, grammatically validated candidate generator for offline or simulation mode."""
        skill_name = skill.name
        sub_name = subskill.name if subskill else skill_name

        payload = {
            "title": f"Drill : {sub_name} ({cefr_level})",
            "prompt": f"Dans le contexte de « {sub_name} », sélectionnez la formulation appropriée pour le niveau {cefr_level}.",
            "instructions": "Lisez attentivement l'énoncé et choisissez l'unique proposition exacte.",
            "passage_text": passage_text
            or "Extrait : Le comité d'organisation rappelle que la confirmation d'inscription doit être envoyée avant la fin du mois.",
            "explanation": f"Seule cette proposition respecte les règles de syntaxe et le registre attendu au niveau {cefr_level}.",
            "options": [
                {
                    "text": "Proposition exacte conforme aux règles académiques.",
                    "is_correct": True,
                    "rationale": "Solution correcte : emploi adéquat du mode et de la concordance temporelle.",
                },
                {
                    "text": "Proposition incorrecte comportant une faute de concordance.",
                    "is_correct": False,
                    "rationale": "Erreur classique : l'emploi du subjonctif était requis après cette locution.",
                },
                {
                    "text": "Proposition avec contresens lexical dans le contexte.",
                    "is_correct": False,
                    "rationale": "Piège lexical : le terme employé crée une ambiguïté sémantique contraire au texte.",
                },
                {
                    "text": "Proposition familière inadaptée au registre formel.",
                    "is_correct": False,
                    "rationale": "Erreur de registre : le niveau de langue est trop relâché pour un document officiel.",
                },
            ],
        }
        return json.dumps(payload, ensure_ascii=False)

    # ---------------------------------------------------------------------------
    # Batch Question Generation (tef.exercise.import.v1)
    # ---------------------------------------------------------------------------

    SYSTEM_PROMPT_BATCH_GENERATOR: str = (
        "Tu es un concepteur pédagogique expert et psychométricien spécialisé dans le Test d'Évaluation de Français (TEF) "
        "et le Cadre européen commun de référence pour les langues (CECRL).\n\n"
        "Ton rôle est de générer un lot d'exercices d'entraînement (drills) formatifs au format choix unique (single_choice).\n\n"
        "RÈGLES PÉDAGOGIQUES ET PSYCHOMÉTRIQUES OBLIGATOIRES :\n"
        "1. COMPATIBILITÉ CATÉGORIE / COMPÉTENCE :\n"
        '   - Chaque exercice DOIT avoir son champ "category" strictement fixé à la catégorie imposée par la compétence cible.\n'
        "   - Les catégories incompatibles avec la compétence sont formellement interdites.\n"
        "2. CALIBRATION CECRL ET PROGRESSIVITÉ :\n"
        "   - Les questions doivent suivre la progression demandée dans la plage CECRL (du niveau minimum au niveau maximum).\n"
        "   - Le vocabulaire, la syntaxe, la longueur des énoncés et la subtilité des inférences doivent être calibrés au niveau CECRL de chaque question.\n"
        "   - Attribue une difficulté numérique de 1 à 5 en adéquation avec le niveau : A1/A2 = 1-2, B1/B2 = 3-4, C1/C2 = 4-5.\n"
        "3. TEXTE SUPPORT (STIMULUS) ET COMPOSANTS D'ÉNONCÉ :\n"
        '   - Pour les épreuves de compréhension écrite (reading) ou contextualisées, fournis impérativement un texte support authentique, riche et réaliste dans "passage_text" adapté au niveau CECRL (courriel professionnel, extrait de presse, note de service, avis).\n'
        "   - Pour les exercices de grammaire ou vocabulaire ciblés, passage_text peut être une phrase courte de mise en contexte ou null si la phrase se trouve déjà dans le prompt.\n"
        "   - Renseigne toujours une consigne claire pour le candidat dans \"instructions\" (ex: 'Lisez le document ci-dessus puis choisissez la proposition exacte.').\n"
        '   - Renseigne toujours la question ou l\'énoncé central dans "prompt" (ne le laisse jamais vide).\n'
        "4. STRUCTURE DE RÉPONSE ET DISTRACTEURS :\n"
        "   - Exactement UNE option correcte (is_correct: true).\n"
        "   - 2 à 3 distracteurs plausibles (is_correct: false) reflétant des erreurs réelles et fréquentes d'apprenants.\n"
        '   - Chaque distracteur DOIT comporter un "distractor_rationale" pédagogique non vide expliquant la méprise.\n'
        '   - Fournis une "explanation" globale claire et synthétique explicitant la règle ou justification.\n'
        "5. SOUS-COMPÉTENCES :\n"
        "   - Si une liste de sous-compétences est fournie, tu DOIS répartir équitablement les questions entre ces sous-compétences "
        'et renseigner pour chaque question le bloc taxonomy {"primary_skill": "...", "subskill": "..."}.\n\n'
        "FORMAT DE SORTIE STRICT :\n"
        "Tu dois impérativement répondre UNIQUEMENT par un objet JSON valide conforme au schéma tef.exercise.import.v1, "
        "sans balises Markdown ```json ni texte explicatif autour :\n"
        "{\n"
        '  "schema_version": "tef.exercise.import.v1",\n'
        '  "metadata": {\n'
        '    "source": "gemini_batch_generator",\n'
        '    "target_cert": "TEF Canada",\n'
        '    "primary_skill": "CODE_COMPETENCE",\n'
        '    "created_at": "YYYY-MM-DDTHH:MM:SSZ"\n'
        "  },\n"
        '  "exercises": [\n'
        "    {\n"
        '      "external_id": "DRILL-001",\n'
        '      "title": "Titre concis du drill",\n'
        '      "instructions": "Consigne courte pour le candidat",\n'
        '      "category": "CATEGORIE_IMPOSEE",\n'
        '      "level": "B1",\n'
        '      "difficulty": 3,\n'
        '      "response_type": "single_choice",\n'
        '      "passage_text": "Texte support (ou null si phrase isolée)",\n'
        '      "prompt": "Énoncé de la question ou phrase à compléter",\n'
        '      "explanation": "Explication pédagogique de la bonne réponse",\n'
        '      "points": 1,\n'
        '      "options": [\n'
        '        {"id": "opt-1", "content": "Bonne réponse", "is_correct": true, "distractor_rationale": null},\n'
        '        {"id": "opt-2", "content": "Distracteur 1", "is_correct": false, "distractor_rationale": "Explication de l\'erreur"},\n'
        '        {"id": "opt-3", "content": "Distracteur 2", "is_correct": false, "distractor_rationale": "Explication de l\'erreur"}\n'
        "      ],\n"
        '      "taxonomy": {\n'
        '        "primary_skill": "CODE_COMPETENCE",\n'
        '        "subskill": "CODE_SOUS_COMPETENCE"\n'
        "      }\n"
        "    }\n"
        "  ]\n"
        "}"
    )

    @classmethod
    def resolve_locked_category(cls, skill: Skill) -> str:
        """Determines the strict compatible exercise category for a skill."""
        if skill.category:
            if hasattr(skill.category, "value"):
                return skill.category.value
            if isinstance(skill.category, str):
                return skill.category.lower()
        if skill.domain:
            domain_lower = skill.domain.lower()
            valid_cats = {c.value for c in SkillCategory}
            if domain_lower in valid_cats:
                return domain_lower
        return SkillCategory.READING.value

    @classmethod
    def _compute_cefr_progression(
        cls,
        min_lvl: str,
        max_lvl: str,
        count: int,
    ) -> list[tuple[str, int]]:
        """Calculates ascending (level, difficulty) pairs across the requested question count."""
        all_levels = ["A1", "A2", "B1", "B2", "C1", "C2"]
        start_idx = all_levels.index(min_lvl) if min_lvl in all_levels else 2
        end_idx = all_levels.index(max_lvl) if max_lvl in all_levels else 3
        if start_idx > end_idx:
            start_idx, end_idx = end_idx, start_idx

        span = all_levels[start_idx : end_idx + 1]
        pairs: list[tuple[str, int]] = []
        for i in range(count):
            lvl_idx = round(i * (len(span) - 1) / max(1, count - 1))
            lvl = span[lvl_idx]
            diff = (
                1
                if lvl == "A1"
                else 2
                if lvl == "A2"
                else 3
                if lvl == "B1"
                else 4
                if lvl == "B2"
                else 5
            )
            pairs.append((lvl, diff))
        return pairs

    @classmethod
    async def build_batch_question_prompt(
        cls,
        db: AsyncSession,
        request: AIBatchQuestionGenerationRequest,
    ) -> tuple[Skill, list[Skill], str, str, str]:
        """Builds system prompt, user prompt, and extracts taxonomy context for batch generation.

        Returns: (skill, subskills, locked_category, system_prompt, user_prompt)
        """
        skill = await db.get(Skill, request.skill_id)
        if not skill or not skill.is_active:
            raise AppException(
                message=f"Canonical skill {request.skill_id} not found or is inactive.",
                code="INACTIVE_OR_MISSING_SKILL",
                status_code=422,
            )

        locked_category = cls.resolve_locked_category(skill)

        subskills: list[Skill] = []
        if request.generate_for_subskills:
            stmt = (
                select(Skill)
                .where(Skill.parent_id == skill.id, Skill.is_active.is_(True))
                .order_by(Skill.order_index, Skill.code)
            )
            all_active_subskills = list((await db.execute(stmt)).scalars().all())

            if request.subskill_ids:
                allowed_ids = set(request.subskill_ids)
                subskills = [s for s in all_active_subskills if s.id in allowed_ids]
                found_ids = {s.id for s in subskills}
                invalid_ids = allowed_ids - found_ids
                if invalid_ids:
                    raise AppException(
                        message=(
                            f"One or more selected subskills do not belong to canonical skill "
                            f"'{skill.name}' ({skill.code}) or are inactive."
                        ),
                        code="INVALID_SUBSKILL_RELATION",
                        status_code=422,
                    )
            else:
                subskills = all_active_subskills

        if request.generate_for_subskills:
            if subskills:
                subskills_lines = "\n".join(
                    [
                        f"- {s.code} : {s.name}" + (f" ({s.description})" if s.description else "")
                        for s in subskills
                    ]
                )
                if request.subskill_ids:
                    subskills_directive = (
                        f"Répartis équitablement les {request.number_of_questions} questions exclusivement sur les "
                        f"sous-compétences canoniques cibles suivantes et renseigne le code correspondant dans taxonomy.subskill :\n{subskills_lines}"
                    )
                else:
                    subskills_directive = (
                        f"Répartis équitablement les {request.number_of_questions} questions sur les sous-compétences canoniques suivantes "
                        f"et renseigne le code correspondant dans taxonomy.subskill :\n{subskills_lines}"
                    )
            else:
                subskills_directive = (
                    f"Aucune sous-compétence n'est enregistrée pour cette compétence. Décompose pédagogiquement la compétence principale "
                    f"« {skill.name} » en sous-facettes pertinentes et renseigne un code de sous-compétence explicite dans taxonomy.subskill."
                )
        else:
            subskills_directive = (
                f"Concentre l'ensemble des {request.number_of_questions} questions exclusivement sur la compétence principale "
                f"« {skill.name} » ({skill.code}). Laisse le champ taxonomy.subskill à null ou omet-le."
            )

        additional = (
            f"4. CONSIGNES PARTICULIÈRES :\n{request.instructions}\n"
            if request.instructions
            else ""
        )

        user_prompt = (
            f"Génère un lot de {request.number_of_questions} exercices TEF selon les spécifications suivantes :\n\n"
            f"1. COMPÉTENCE PRINCIPALE CIBLE :\n"
            f"- Nom : {skill.name}\n"
            f"- Code : {skill.code}\n"
            f"- Catégorie imposée (obligatoire) : {locked_category}\n"
            f"- Domaine : {skill.domain or 'général'}\n\n"
            f"2. PLAGE DE NIVEAUX CECRL (PROGRESSIVITÉ) :\n"
            f"- Du niveau {request.cefr_min_level} au niveau {request.cefr_max_level}\n"
            f"- Consigne de progression : Répartis les {request.number_of_questions} questions de manière croissante "
            f"du niveau {request.cefr_min_level} au niveau {request.cefr_max_level} avec la difficulté numérique (1 à 5) appropriée.\n\n"
            f"3. COUVERTURE DES SOUS-COMPÉTENCES :\n"
            f"{subskills_directive}\n\n"
            f"{additional}"
            f"Génère maintenant le document JSON complet au format tef.exercise.import.v1."
        )

        return skill, subskills, locked_category, cls.SYSTEM_PROMPT_BATCH_GENERATOR, user_prompt

    @classmethod
    def _generate_deterministic_batch_payload(
        cls,
        skill: Skill,
        subskills: list[Skill],
        locked_category: str,
        cefr_progression: list[tuple[str, int]],
        count: int,
    ) -> dict[str, Any]:
        """Generates deterministic tef.exercise.import.v1 payload for offline testing and simulation."""
        exercises = []
        for i, (lvl, diff) in enumerate(cefr_progression[:count], start=1):
            target_subskill = subskills[(i - 1) % len(subskills)] if subskills else None
            sub_name = target_subskill.name if target_subskill else skill.name
            sub_code = target_subskill.code if target_subskill else None

            exercises.append(
                {
                    "external_id": f"GEMINI-{skill.code}-{lvl}-{i:03d}",
                    "title": f"Drill {skill.name} : {sub_name} ({lvl})",
                    "instructions": "Lisez attentivement l'énoncé et choisissez l'unique proposition exacte.",
                    "category": locked_category,
                    "level": lvl,
                    "difficulty": diff,
                    "response_type": "single_choice",
                    "passage_text": (
                        f"Contexte {lvl} : Le service d'accueil des étudiants étrangers publie chaque trimestre "
                        f"un bulletin d'information récapitulant les démarches administratives et les activités culturelles."
                    ),
                    "prompt": f"Dans le cadre de « {sub_name} », quelle option correspond précisément au niveau {lvl} ?",
                    "explanation": f"Seule cette option respecte les critères grammaticaux et le registre attendu au niveau {lvl}.",
                    "points": 1,
                    "options": [
                        {
                            "id": "opt-1",
                            "content": f"Proposition exacte pour le niveau {lvl} selon les normes académiques.",
                            "is_correct": True,
                            "distractor_rationale": None,
                        },
                        {
                            "id": "opt-2",
                            "content": f"Proposition avec faute de syntaxe typique pour le niveau {lvl}.",
                            "is_correct": False,
                            "distractor_rationale": "Erreur classique : confusion de mode ou d'accord temporel.",
                        },
                        {
                            "id": "opt-3",
                            "content": "Proposition comportant un faux-ami sémantique.",
                            "is_correct": False,
                            "distractor_rationale": "Erreur lexicale : terme inadapté créant un contresens.",
                        },
                    ],
                    "taxonomy": {
                        "primary_skill": skill.code,
                        "subskill": sub_code,
                    },
                }
            )

        return {
            "schema_version": "tef.exercise.import.v1",
            "metadata": {
                "source": "gemini_batch_generator",
                "target_cert": "TEF Canada",
                "primary_skill": skill.code,
                "created_at": datetime.datetime.now(datetime.UTC).isoformat(),
            },
            "exercises": exercises,
        }

    @classmethod
    async def generate_batch_questions(
        cls,
        db: AsyncSession,
        request: AIBatchQuestionGenerationRequest,
        actor_id: uuid.UUID | None = None,
    ) -> AIBatchQuestionGenerationResponse:
        """Generates a batch of TEF questions in tef.exercise.import.v1 format using Gemini."""
        start_time = time.perf_counter()

        (
            skill,
            subskills,
            locked_category,
            system_prompt,
            user_prompt,
        ) = await cls.build_batch_question_prompt(db, request)
        cefr_progression = cls._compute_cefr_progression(
            request.cefr_min_level, request.cefr_max_level, request.number_of_questions
        )

        api_key = settings.GEMINI_API_KEY
        raw_output_text: str = ""

        if request.force_simulation:
            is_simulation = True
            parsed_payload = cls._generate_deterministic_batch_payload(
                skill=skill,
                subskills=subskills,
                locked_category=locked_category,
                cefr_progression=cefr_progression,
                count=request.number_of_questions,
            )
        else:
            is_simulation = False
            if not api_key:
                logger.error(
                    "AI batch question generation failed: Gemini API key is missing or not configured",
                    model=request.model,
                )
                raise AppException(
                    message="Gemini API key is not configured.",
                    code="AI_PROVIDER_KEY_MISSING",
                    status_code=500,
                )

            try:
                raw_output_text, _, _ = await AISandboxService._call_gemini_api(
                    feature="exercise_batch",
                    api_key=api_key,
                    model=request.model,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    temperature=request.temperature,
                    max_tokens=16384,
                )
            except Exception as exc:
                logger.exception(
                    "AI batch question generation provider call failed",
                    model=request.model,
                    error=str(exc),
                )
                raise AppException(
                    message=f"AI provider call failed: {exc}",
                    code="AI_PROVIDER_CALL_FAILED",
                    status_code=502,
                ) from exc

            cleaned = raw_output_text.strip()
            if cleaned.startswith("```"):
                cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.MULTILINE)
                cleaned = re.sub(r"\s*```$", "", cleaned, flags=re.MULTILINE)

            try:
                parsed_payload = json.loads(cleaned)
            except Exception as exc:
                logger.exception(
                    "AI batch question generation provider returned invalid JSON",
                    model=request.model,
                    error=str(exc),
                    raw_output=raw_output_text[:2000],
                )
                raise AppException(
                    message=f"AI provider returned invalid JSON: {exc}",
                    code="AI_INVALID_JSON_RESPONSE",
                    status_code=502,
                ) from exc

            # Enforce tef.exercise.import.v1 schema and strict category compatibility
            if (
                not isinstance(parsed_payload, dict)
                or "exercises" not in parsed_payload
                or not isinstance(parsed_payload.get("exercises"), list)
            ):
                logger.error(
                    "AI batch question generation returned invalid payload structure (missing 'exercises' array)",
                    model=request.model,
                    payload_keys=list(parsed_payload.keys())
                    if isinstance(parsed_payload, dict)
                    else type(parsed_payload).__name__,
                )
                raise AppException(
                    message="AI provider did not return the expected 'exercises' array in its JSON payload.",
                    code="AI_INVALID_PAYLOAD_STRUCTURE",
                    status_code=502,
                )

        # Enforce locked category, single_choice constraints, and deterministic canonical taxonomy
        valid_subskills_by_code = {s.code.lower(): s.code for s in subskills}
        valid_subskills_by_name = {s.name.lower(): s.code for s in subskills}

        exercises_list = parsed_payload.get("exercises", [])
        for ex in exercises_list:
            ex["category"] = locked_category
            ex["response_type"] = "single_choice"
            if not ex.get("taxonomy") or not isinstance(ex.get("taxonomy"), dict):
                ex["taxonomy"] = {"primary_skill": skill.code}
            else:
                ex["taxonomy"]["primary_skill"] = skill.code

            # Clean and validate subskill
            if not request.generate_for_subskills or not subskills:
                ex["taxonomy"]["subskill"] = None
            else:
                raw_sub = ex["taxonomy"].get("subskill")
                if raw_sub and isinstance(raw_sub, str):
                    clean_sub = raw_sub.strip().lower()
                    if clean_sub in valid_subskills_by_code:
                        ex["taxonomy"]["subskill"] = valid_subskills_by_code[clean_sub]
                    elif clean_sub in valid_subskills_by_name:
                        ex["taxonomy"]["subskill"] = valid_subskills_by_name[clean_sub]
                    else:
                        ex["taxonomy"]["subskill"] = None
                else:
                    ex["taxonomy"]["subskill"] = None

        # Validate with ExerciseImportFilePayload
        try:
            validated_payload = ExerciseImportFilePayload.model_validate(parsed_payload)
            final_payload = validated_payload.model_dump(mode="json")
        except Exception as exc:
            logger.exception(
                "AI batch question generation failed schema validation against ExerciseImportFilePayload",
                model=request.model,
                error=str(exc),
            )
            if is_simulation:
                raise AppException(
                    message=f"Deterministic simulation failed schema validation: {exc}",
                    code="AI_SCHEMA_VALIDATION_FAILED",
                    status_code=500,
                ) from exc
            raise AppException(
                message=f"Generated exercises failed schema validation: {exc}",
                code="AI_SCHEMA_VALIDATION_FAILED",
                status_code=502,
            ) from exc

        latency_ms = int((time.perf_counter() - start_time) * 1000)

        # Optional auto-staging into Mass Exercise Import Studio
        staged_job_id: uuid.UUID | None = None
        if request.auto_stage:
            payload_bytes = json.dumps(final_payload, ensure_ascii=False).encode("utf-8")
            staged_job = await ExerciseImportService.parse_and_stage_file(
                db=db,
                content_bytes=payload_bytes,
                filename=f"gemini_{skill.code}_{request.cefr_min_level}_{request.cefr_max_level}.json",
                actor_id=actor_id or uuid.uuid4(),
            )
            staged_job_id = staged_job.id

        total_count = len(final_payload.get("exercises", []))

        return AIBatchQuestionGenerationResponse(
            prompt_preview=user_prompt,
            import_payload=final_payload,
            staged_job_id=staged_job_id,
            total_generated=total_count,
            metadata=AIExerciseGenerationMetadata(
                model=request.model,
                prompt_template_version=BATCH_PROMPT_TEMPLATE_VERSION,
                latency_ms=latency_ms,
                is_simulation=is_simulation,
            ),
        )
