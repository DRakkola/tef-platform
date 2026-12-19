import uuid

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.admin.enums import SkillDimension, SkillTagRole, TaxonomyLifecycleStatus
from app.modules.admin.models import TaxonomyVersion
from app.modules.assessments.enums import (
    AssessmentType,
    NavigationPolicy,
    QuestionType,
    ScoringPolicy,
)
from app.modules.assessments.models import (
    Assessment,
    AssessmentSection,
    AssessmentSectionQuestion,
    Question,
    QuestionOption,
    QuestionSkillTag,
    Skill,
    TaskType,
)
from app.modules.learning.enums import SkillCategory

logger = structlog.get_logger("tef-api.assessments.seed")


async def seed_demo_assessments(db: AsyncSession) -> None:
    """Idempotently seed skills and sample Reading and Listening demo assessments."""
    from app.modules.admin.reading_taxonomy_data import seed_reading_taxonomy

    await seed_reading_taxonomy(db)

    # Check if demo assessment already seeded
    existing_asmt = await db.scalar(
        select(Assessment).where(Assessment.title == "TEF Compréhension Écrite — Test Démo")
    )
    if existing_asmt:
        logger.info("demo_assessments_already_seeded")
        return

    # Resolve active taxonomy version
    active_tax = await db.scalar(
        select(TaxonomyVersion).where(TaxonomyVersion.status == TaxonomyLifecycleStatus.ACTIVE)
    )
    if not active_tax:
        active_tax = TaxonomyVersion(
            id=uuid.uuid4(),
            version="v2.0.0-canonical",
            name="TEF Canada Standard Taxonomy 2026",
            status=TaxonomyLifecycleStatus.ACTIVE,
        )
        db.add(active_tax)
        await db.flush()
    tax_ver_id = active_tax.id

    if active_tax.version == "v2-diagnostic":
        logger.info("managed_diagnostic_release_skips_legacy_demo_content")
        return
    if active_tax.version == "v1":
        listening_skill = await db.scalar(
            select(Skill).where(
                Skill.taxonomy_version_id == tax_ver_id, Skill.code == "comprehension"
            )
        )
        listening_announcement = await db.scalar(
            select(Skill).where(
                Skill.taxonomy_version_id == tax_ver_id, Skill.code == "identify_specific_detail"
            )
        )
        listening_interview = await db.scalar(
            select(Skill).where(
                Skill.taxonomy_version_id == tax_ver_id, Skill.code == "identify_main_idea"
            )
        )
    else:
        # Create listening competency container for demo listening assessment
        listening_skill = await db.scalar(
            select(Skill).where(Skill.code == "listening_comprehension")
        )
        if not listening_skill:
            listening_skill = Skill(
                taxonomy_version_id=tax_ver_id,
                code="listening_comprehension",
                name="Compréhension orale",
                dimension=SkillDimension.REASONING,
                domain="listening",
                category=SkillCategory.LISTENING,
                description="Capacité à écouter et comprendre des annonces, conversations et émissions en français.",
            )
            db.add(listening_skill)
            await db.flush()

        listening_announcement = await db.scalar(
            select(Skill).where(Skill.code == "listening_announcement")
        )
        if not listening_announcement:
            listening_announcement = Skill(
                taxonomy_version_id=tax_ver_id,
                code="listening_announcement",
                name="Compréhension d'annonces publiques",
                dimension=SkillDimension.REASONING,
                domain="listening",
                category=SkillCategory.LISTENING,
                parent_id=listening_skill.id,
            )
            db.add(listening_announcement)

        listening_interview = await db.scalar(
            select(Skill).where(Skill.code == "listening_interview")
        )
        if not listening_interview:
            listening_interview = Skill(
                taxonomy_version_id=tax_ver_id,
                code="listening_interview",
                name="Suivi d'un entretien thématique",
                dimension=SkillDimension.REASONING,
                domain="listening",
                category=SkillCategory.LISTENING,
                parent_id=listening_skill.id,
            )
            db.add(listening_interview)

        await db.flush()

    # 2. Reading Assessment
    reading_assessment = Assessment(
        title="TEF Compréhension Écrite — Test Démo",
        description="Évaluation représentative des formats de lecture TEF (annonces, textes informatifs et argumentatifs).",
        assessment_type=AssessmentType.READING,
        duration_seconds=3600,  # 60 minutes
        navigation_policy=NavigationPolicy.FREE,
        scoring_policy=ScoringPolicy.STANDARD_POINTS,
        pass_percentage=70.0,
        is_published=True,
    )
    db.add(reading_assessment)
    await db.flush()

    # Section A: Annonces du quotidien
    sec_read_a = AssessmentSection(
        assessment_id=reading_assessment.id,
        title="Section A — Documents de la vie quotidienne",
        instructions="Lisez les documents suivants et choisissez l'unique réponse correcte pour chaque question.",
        order_index=0,
        passage_text="AVIS DE LA BIBLIOTHÈQUE MUNICIPALE : En raison de travaux de rénovation énergétique, les salles d'étude du deuxième étage seront fermées du 1er au 15 octobre. Le service d'emprunt au rez-de-chaussée reste accessible aux horaires habituels.",
    )
    db.add(sec_read_a)
    await db.flush()

    # Resolve canonical reading task types and competencies
    daily_doc_tt = await db.scalar(select(TaskType).where(TaskType.code == "daily_document"))
    press_art_tt = await db.scalar(select(TaskType).where(TaskType.code == "press_article"))

    canon_detail = await db.scalar(
        select(Skill).where(
            Skill.taxonomy_version_id == tax_ver_id,
            Skill.code
            == (
                "identify_specific_detail"
                if active_tax.version == "v1"
                else "reasoning_identify_specific_detail"
            ),
        )
    )
    canon_vocab = await db.scalar(
        select(Skill).where(
            Skill.taxonomy_version_id == tax_ver_id,
            Skill.code
            == ("vocabulary_in_context" if active_tax.version == "v1" else "lang_vocab_in_context"),
        )
    )
    canon_main_idea = await db.scalar(
        select(Skill).where(
            Skill.taxonomy_version_id == tax_ver_id,
            Skill.code
            == (
                "identify_main_idea"
                if active_tax.version == "v1"
                else "reasoning_identify_main_idea"
            ),
        )
    )
    canon_paraphrase = await db.scalar(
        select(Skill).where(
            Skill.taxonomy_version_id == tax_ver_id,
            Skill.code
            == (
                "paraphrase_and_synonym_recognition"
                if active_tax.version == "v1"
                else "lang_paraphrase_and_synonyms"
            ),
        )
    )

    # Question 1 (Reading Sec A)
    q1_r = Question(
        prompt="Que pouvez-vous faire à la bibliothèque pendant la première quinzaine d'octobre ?",
        question_type=QuestionType.SINGLE_CHOICE,
        order_index=0,
        level="A2",
        difficulty=2,
        points=1,
        task_type_id=daily_doc_tt.id if daily_doc_tt else None,
        explanation="Le texte précise que le service d'emprunt reste accessible au rez-de-chaussée, alors que les salles d'étude sont fermées.",
    )
    db.add(q1_r)
    await db.flush()
    db.add(
        AssessmentSectionQuestion(
            assessment_section_id=sec_read_a.id, question_id=q1_r.id, order_index=0
        )
    )

    db.add_all(
        [
            QuestionOption(
                question_id=q1_r.id,
                content="Emprunter des livres au rez-de-chaussée.",
                order_index=0,
                is_correct=True,
                explanation="Correct : le service d'emprunt demeure ouvert aux horaires réguliers.",
            ),
            QuestionOption(
                question_id=q1_r.id,
                content="Travailler dans les salles d'étude du deuxième étage.",
                order_index=1,
                is_correct=False,
                explanation="Faux : ces salles sont spécifiquement fermées pour rénovation.",
            ),
            QuestionOption(
                question_id=q1_r.id,
                content="Participer à une réunion d'information énergétique.",
                order_index=2,
                is_correct=False,
                explanation="Faux : aucune réunion n'est mentionnée.",
            ),
            QuestionOption(
                question_id=q1_r.id,
                content="Visiter les nouveaux locaux rénovés.",
                order_index=3,
                is_correct=False,
                explanation="Faux : les travaux débutent à peine.",
            ),
        ]
    )

    if (
        canon_detail is None
        or canon_vocab is None
        or canon_main_idea is None
        or canon_paraphrase is None
        or listening_skill is None
    ):
        raise RuntimeError("Canonical reading or listening skills not found")

    db.add_all(
        [
            QuestionSkillTag(
                question_id=q1_r.id,
                skill_id=canon_detail.id,
                role=SkillTagRole.PRIMARY,
                weight=1.0,
            ),
            QuestionSkillTag(
                question_id=q1_r.id,
                skill_id=canon_vocab.id,
                role=SkillTagRole.PRIMARY,
                weight=1.0,
            ),
        ]
    )

    # Section B: Article de société
    sec_read_b = AssessmentSection(
        assessment_id=reading_assessment.id,
        title="Section B — Article de presse et faits de société",
        instructions="Lisez l'extrait d'article et répondez aux questions correspondantes.",
        order_index=1,
        passage_text="La municipalité de Saint-Denis a inauguré un nouveau réseau de pistes cyclables protégées reliant le centre-ville aux zones d'activités périphériques. L'objectif avoué est de réduire le recours à l'automobile individuelle de 25% d'ici cinq ans. Si les associations d'usagers saluent unanimement une avancée sécuritaire majeure, certains commerçants craignent une raréfaction des places de stationnement.",
    )
    db.add(sec_read_b)
    await db.flush()

    # Question 2 (Reading Sec B)
    q2_r = Question(
        prompt="Quel est l'objectif principal visé par la municipalité à travers ce nouvel aménagement ?",
        question_type=QuestionType.SINGLE_CHOICE,
        order_index=0,
        level="B1",
        difficulty=3,
        points=2,
        task_type_id=press_art_tt.id if press_art_tt else None,
        explanation="L'article mentionne explicitement : 'L'objectif avoué est de réduire le recours à l'automobile individuelle de 25% d'ici cinq ans'.",
    )
    db.add(q2_r)
    await db.flush()
    db.add(
        AssessmentSectionQuestion(
            assessment_section_id=sec_read_b.id, question_id=q2_r.id, order_index=0
        )
    )

    db.add_all(
        [
            QuestionOption(
                question_id=q2_r.id,
                content="Diminuer l'utilisation des véhicules personnels de 25%.",
                order_index=0,
                is_correct=True,
            ),
            QuestionOption(
                question_id=q2_r.id,
                content="Créer de nouvelles places de parking pour les commerces.",
                order_index=1,
                is_correct=False,
            ),
            QuestionOption(
                question_id=q2_r.id,
                content="Augmenter les tarifs de transport en commun.",
                order_index=2,
                is_correct=False,
            ),
            QuestionOption(
                question_id=q2_r.id,
                content="Fermer l'accès du centre-ville à tous les cyclistes.",
                order_index=3,
                is_correct=False,
            ),
        ]
    )

    db.add_all(
        [
            QuestionSkillTag(
                question_id=q2_r.id,
                skill_id=canon_main_idea.id,
                role=SkillTagRole.PRIMARY,
                weight=1.0,
            ),
            QuestionSkillTag(
                question_id=q2_r.id,
                skill_id=canon_paraphrase.id,
                role=SkillTagRole.PRIMARY,
                weight=1.0,
            ),
        ]
    )

    # 3. Listening Assessment
    listening_assessment = Assessment(
        title="TEF Compréhension Orale — Test Démo",
        description="Évaluation de la compréhension de messages oraux, annonces publiques et émissions de radio.",
        assessment_type=AssessmentType.LISTENING,
        duration_seconds=2400,  # 40 minutes
        navigation_policy=NavigationPolicy.FREE,
        scoring_policy=ScoringPolicy.STANDARD_POINTS,
        pass_percentage=70.0,
        is_published=True,
    )
    db.add(listening_assessment)
    await db.flush()

    # Section A: Annonce publique sonore
    sec_listen_a = AssessmentSection(
        assessment_id=listening_assessment.id,
        title="Section A — Messages et annonces publiques",
        instructions="Écoutez l'extrait audio et choisissez l'unique réponse correcte.",
        order_index=0,
        media_url="https://storage.tef-platform.local/audio/demo_announcement_gare.mp3",
        passage_text="[Transcription de l'annonce] 'Mesdames, messieurs, le train Intercités numéro 4512 à destination de Bordeaux Saint-Jean, départ initialement prévu à 14h15 voie 4, partira exceptionnellement voie 9 à 14h25. Veuillez vous diriger vers le passage souterrain B.'",
    )
    db.add(sec_listen_a)
    await db.flush()

    q1_l = Question(
        prompt="Quelle modification est communiquée aux voyageurs de ce train ?",
        question_type=QuestionType.SINGLE_CHOICE,
        order_index=0,
        level="A2",
        difficulty=2,
        points=1,
        explanation="L'annonce indique un changement de voie (voie 9 au lieu de 4) et un léger retard (14h25 au lieu de 14h15).",
    )
    db.add(q1_l)
    await db.flush()
    db.add(
        AssessmentSectionQuestion(
            assessment_section_id=sec_listen_a.id, question_id=q1_l.id, order_index=0
        )
    )

    db.add_all(
        [
            QuestionOption(
                question_id=q1_l.id,
                content="Le train changera de quai et partira avec dix minutes de retard.",
                order_index=0,
                is_correct=True,
            ),
            QuestionOption(
                question_id=q1_l.id,
                content="Le voyage est annulé en raison de problèmes techniques.",
                order_index=1,
                is_correct=False,
            ),
            QuestionOption(
                question_id=q1_l.id,
                content="Le train partira en avance depuis la voie 4.",
                order_index=2,
                is_correct=False,
            ),
            QuestionOption(
                question_id=q1_l.id,
                content="Tous les billets doivent être échangés au guichet principal.",
                order_index=3,
                is_correct=False,
            ),
        ]
    )

    db.add(
        QuestionSkillTag(
            question_id=q1_l.id,
            skill_id=listening_skill.id,
            role=SkillTagRole.PRIMARY,
            weight=1.0,
        )
    )

    await db.flush()
    logger.info("demo_assessments_seeded_successfully")
