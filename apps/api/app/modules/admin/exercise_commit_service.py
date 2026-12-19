"""Service for strict eligibility verification, atomic batch committing,
and idempotent creation of unpublished Exercise drafts from staging rows.
"""

from __future__ import annotations

import uuid
from typing import Any

import structlog
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppException
from app.modules.admin.enums import ContentStatus
from app.modules.admin.exercise_import_models import (
    ExerciseImportJob,
    ExerciseImportRow,
)
from app.modules.admin.exercise_import_schemas import (
    CommitEligibilityItem,
    CommitRowOutcome,
    JobCommitEligibilityResponse,
    JobCommitResponse,
    RowsCommitResponse,
)
from app.modules.admin.schemas import (
    AdminExerciseCreate,
    AdminExerciseSkillTagCreate,
)
from app.modules.admin.service import AdminContentService, AuditService
from app.modules.admin.tagging_service import TaggingValidationEngine
from app.modules.assessments.enums import QuestionType
from app.modules.assessments.models import Skill
from app.modules.learning.enums import SkillCategory
from app.modules.learning.models import Exercise

logger = structlog.get_logger(__name__)

SUPPORTED_RESPONSE_TYPES = {"single_choice"}


class ExerciseCommitService:
    """Orchestrates transactional commit of staged import exercises into unpublished Exercise drafts."""

    @classmethod
    async def check_row_commit_eligibility(
        cls,
        db: AsyncSession,
        row: ExerciseImportRow,
    ) -> tuple[bool, list[str], list[AdminExerciseSkillTagCreate]]:
        """Verify all deterministic, taxonomy, duplicate, and human-approval gates for a row.

        Returns:
            (is_eligible, blocking_reasons, validated_skill_tags)
        """
        blocking_reasons: list[str] = []
        skill_tags: list[AdminExerciseSkillTagCreate] = []

        # 1. Deterministic validation check
        if row.validation_status != "valid":
            blocking_reasons.append("La ligne n'a pas passé la validation déterministe de contenu.")

        payload = row.normalized_payload or {}
        r_type = (payload.get("response_type") or "single_choice").strip().lower()
        if r_type not in SUPPORTED_RESPONSE_TYPES:
            blocking_reasons.append(f"Format de réponse non supporté pour le commit : '{r_type}'.")

        # 2. Duplicate resolution check
        if row.duplicate_resolution == "skip":
            blocking_reasons.append("Ligne explicitement marquée comme ignorée (skip).")
        elif (
            row.duplicate_status == "exact_duplicate" and row.duplicate_resolution != "keep_as_new"
        ):
            blocking_reasons.append(
                "Doublon exact détecté. Une résolution explicite ('keep_as_new' ou 'skip') est obligatoire."
            )

        # 3. Taxonomy verification & human-approval check
        if row.taxonomy_status == "unresolved":
            blocking_reasons.append("La taxonomie de l'exercice est non résolue.")

        # Require human review for any AI suggestion
        if (
            (
                row.taxonomy_status in ("ai_suggested_high", "ai_suggested_medium")
                or row.ai_confidence is not None
            )
            and not row.is_human_reviewed
            and row.taxonomy_status != "human_approved"
        ):
            blocking_reasons.append(
                "Une suggestion de taxonomie assistée par IA requiert une approbation humaine explicite avant commit."
            )

        # Revalidate canonical taxonomy records in DB at commit time
        primary_id = None
        subskill_id = None
        secondary_tags_raw: list[dict[str, Any]] = []

        if row.approved_taxonomy:
            raw_p = row.approved_taxonomy.get("primary_skill_id")
            primary_id = uuid.UUID(raw_p) if isinstance(raw_p, str) else raw_p
            raw_s = row.approved_taxonomy.get("subskill_id")
            subskill_id = uuid.UUID(raw_s) if isinstance(raw_s, str) else raw_s
            secondary_tags_raw = row.approved_taxonomy.get("secondary_skills") or []
        else:
            primary_id = row.resolved_skill_id
            subskill_id = row.resolved_subskill_id
            if row.taxonomy_suggestions:
                secondary_tags_raw = (
                    row.taxonomy_suggestions.get("suggested_secondary_skills") or []
                )

        if not primary_id:
            blocking_reasons.append("Aucune compétence principale valide n'est assignée.")
            return False, blocking_reasons, []

        primary_skill = (
            await db.execute(select(Skill).where(Skill.id == primary_id))
        ).scalar_one_or_none()
        if not primary_skill:
            blocking_reasons.append(f"Compétence principale introuvable : {primary_id}.")
        elif not primary_skill.is_active:
            blocking_reasons.append(
                f"La compétence '{primary_skill.code}' a été archivée et ne peut plus être assignée."
            )

        if subskill_id:
            subskill = (
                await db.execute(select(Skill).where(Skill.id == subskill_id))
            ).scalar_one_or_none()
            if not subskill:
                blocking_reasons.append(f"Sous-compétence introuvable : {subskill_id}.")
            elif not subskill.is_active:
                blocking_reasons.append(f"La sous-compétence '{subskill.code}' a été archivée.")
            elif subskill.parent_id != primary_id:
                blocking_reasons.append(
                    f"La sous-compétence '{subskill.code}' ne dépend pas de la compétence principale assignée."
                )

        # Build primary and secondary skill tags
        if not blocking_reasons and primary_skill:
            primary_weight = 1.0
            if secondary_tags_raw:
                # Deduct secondary weights if within same dimension
                total_sec = sum(float(s.get("weight", 0.0)) for s in secondary_tags_raw)
                primary_weight = max(0.1, round(1.0 - total_sec, 2))

            skill_tags.append(
                AdminExerciseSkillTagCreate(
                    skill_id=primary_skill.id,
                    subskill_id=subskill_id,
                    role="primary",
                    weight=primary_weight,
                )
            )

            for sec in secondary_tags_raw:
                s_id_raw = sec.get("skill_id")
                sec_id = uuid.UUID(s_id_raw) if isinstance(s_id_raw, str) else s_id_raw
                if not isinstance(sec_id, uuid.UUID):
                    raise TypeError("Missing secondary skill ID")
                sub_id_raw = sec.get("subskill_id")
                sec_sub_id = uuid.UUID(sub_id_raw) if isinstance(sub_id_raw, str) else sub_id_raw
                sec_weight = float(sec.get("weight", 0.2))
                sec_role = sec.get("role", "secondary")

                skill_tags.append(
                    AdminExerciseSkillTagCreate(
                        skill_id=sec_id,
                        subskill_id=sec_sub_id,
                        role=sec_role,
                        weight=sec_weight,
                        context=sec.get("context"),
                    )
                )

            # Re-run TaggingValidationEngine fail-closed
            try:
                await TaggingValidationEngine.validate_skill_tags(db=db, tags=skill_tags)
            except AppException as e:
                blocking_reasons.append(f"Validation taxonomique échouée : {e.message}")
            except (ValueError, TypeError, KeyError, AppException, SQLAlchemyError) as e:
                blocking_reasons.append(f"Erreur de validation taxonomique : {e!s}")

        is_eligible = len(blocking_reasons) == 0
        return is_eligible, blocking_reasons, skill_tags

    @classmethod
    async def get_job_commit_eligibility(
        cls,
        db: AsyncSession,
        job_id: uuid.UUID,
    ) -> JobCommitEligibilityResponse:
        """Evaluate commit eligibility for every staged row in the job."""
        stmt = (
            select(ExerciseImportRow)
            .where(ExerciseImportRow.job_id == job_id)
            .order_by(ExerciseImportRow.row_number.asc())
        )
        rows = list((await db.execute(stmt)).scalars().all())

        items: list[CommitEligibilityItem] = []
        eligible_count = 0
        blocked_count = 0
        already_committed_count = 0

        for r in rows:
            if r.commit_status == "committed":
                already_committed_count += 1
                items.append(
                    CommitEligibilityItem(
                        row_id=r.id,
                        row_number=r.row_number,
                        is_eligible=False,
                        blocking_reasons=["Déjà commité en exercice canonical."],
                        duplicate_status=r.duplicate_status,
                        duplicate_resolution=r.duplicate_resolution,
                        taxonomy_status=r.taxonomy_status,
                        is_human_reviewed=r.is_human_reviewed,
                    )
                )
                continue

            is_eligible, issues, _ = await cls.check_row_commit_eligibility(db, r)
            if is_eligible:
                eligible_count += 1
            else:
                blocked_count += 1

            items.append(
                CommitEligibilityItem(
                    row_id=r.id,
                    row_number=r.row_number,
                    is_eligible=is_eligible,
                    blocking_reasons=issues,
                    duplicate_status=r.duplicate_status,
                    duplicate_resolution=r.duplicate_resolution,
                    taxonomy_status=r.taxonomy_status,
                    is_human_reviewed=r.is_human_reviewed,
                )
            )

        return JobCommitEligibilityResponse(
            job_id=job_id,
            total_rows=len(rows),
            eligible_rows=eligible_count,
            blocked_rows=blocked_count,
            already_committed_rows=already_committed_count,
            items=items,
        )

    @classmethod
    async def commit_row(
        cls,
        db: AsyncSession,
        row: ExerciseImportRow,
        actor_id: uuid.UUID | None = None,
    ) -> tuple[Exercise | None, str]:
        """Commit an individual row into an unpublished draft Exercise within an isolated savepoint.

        Returns:
            (created_exercise, outcome_status)
        """
        # Idempotency: if already committed and points to an existing exercise, return it
        if row.commit_status == "committed" and row.created_exercise_id is not None:
            existing = (
                await db.execute(select(Exercise).where(Exercise.id == row.created_exercise_id))
            ).scalar_one_or_none()
            if existing:
                return existing, "already_committed"

        if row.duplicate_resolution == "skip" or row.commit_status == "skipped":
            row.commit_status = "skipped"
            await db.flush()
            return None, "skipped"

        # Check strict eligibility
        is_eligible, issues, skill_tags = await cls.check_row_commit_eligibility(db, row)
        if not is_eligible:
            raise AppException(
                message=f"Ligne {row.row_number} non éligible au commit : {'; '.join(issues)}",
                code="INELIGIBLE_FOR_COMMIT",
                status_code=422,
                details=[{"issues": issues}],
            )

        payload = row.normalized_payload or {}
        raw_cat = payload.get("category", "reading")
        cat_enum = SkillCategory(raw_cat) if isinstance(raw_cat, str) else raw_cat

        exercise_payload = AdminExerciseCreate(
            title=payload.get("title", f"Exercice importé ligne {row.row_number}"),
            prompt=payload.get("prompt", ""),
            category=cat_enum,
            level=payload.get("level", "B1"),
            difficulty=int(payload.get("difficulty", 3)),
            question_type=QuestionType.SINGLE_CHOICE,
            response_type=payload.get("response_type", "single_choice"),
            passage_text=payload.get("passage_text"),
            media_url=payload.get("media_url"),
            instructions=payload.get("instructions"),
            explanation=payload.get("explanation"),
            points=int(payload.get("points", 10)),
            options_payload=payload.get("options", []),
            status=ContentStatus.DRAFT,  # STRICTLY UNPUBLISHED DRAFT
            skill_tags=skill_tags,
        )

        # Isolated row savepoint ensures per-row transaction resilience
        async with db.begin_nested():
            created_ex = await AdminContentService.create_exercise(
                db=db,
                payload=exercise_payload,
                actor_id=actor_id,
            )
            # Ensure draft invariants
            created_ex.status = ContentStatus.DRAFT.value
            created_ex.is_published = False

            row.created_exercise_id = created_ex.id
            row.commit_status = "committed"
            row.commit_error = None
            await db.flush()

        await AuditService.log_event(
            db=db,
            actor_user_id=actor_id,
            action="content.exercise_import.row_committed",
            entity_type="exercise_import_row",
            entity_id=row.id,
            payload={
                "job_id": str(row.job_id),
                "row_number": row.row_number,
                "created_exercise_id": str(created_ex.id),
                "is_published": created_ex.is_published,
                "status": created_ex.status,
            },
        )

        return created_ex, "committed"

    @classmethod
    async def commit_job_batch(
        cls,
        db: AsyncSession,
        job_id: uuid.UUID,
        row_ids: list[uuid.UUID] | None = None,
        batch_size: int = 50,
        actor_id: uuid.UUID | None = None,
    ) -> JobCommitResponse:
        """Atomic bounded batch commit of eligible staging rows into unpublished Exercise drafts."""
        job_stmt = select(ExerciseImportJob).where(ExerciseImportJob.id == job_id)
        job = (await db.execute(job_stmt)).scalar_one_or_none()
        if not job:
            raise AppException(
                message="Job d'import introuvable.", code="NOT_FOUND", status_code=404
            )

        if job.status not in (
            "ready_to_commit",
            "staged",
            "partially_committed",
            "failed",
            "committed",
        ):
            raise AppException(
                message=f"Le job ne peut pas être commité dans son statut actuel : '{job.status}'.",
                code="INVALID_JOB_STATE",
                status_code=400,
            )

        # Set job status to committing if not already committed
        if job.status != "committed":
            job.status = "committing"
            await db.flush()

        # Query target rows
        row_stmt = select(ExerciseImportRow).where(ExerciseImportRow.job_id == job_id)
        if row_ids:
            row_stmt = row_stmt.where(ExerciseImportRow.id.in_(row_ids))
        row_stmt = row_stmt.order_by(ExerciseImportRow.row_number.asc())

        # PostgreSQL row-level locking
        if db.bind and db.bind.dialect.name == "postgresql":
            row_stmt = row_stmt.with_for_update(skip_locked=True)

        rows = list((await db.execute(row_stmt)).scalars().all())

        outcomes: list[CommitRowOutcome] = []
        committed_count = 0
        skipped_count = 0
        failed_count = 0
        already_committed_count = 0

        # Process in bounded slices
        for r in rows:
            if r.commit_status == "committed" and r.created_exercise_id:
                already_committed_count += 1
                outcomes.append(
                    CommitRowOutcome(
                        row_id=r.id,
                        row_number=r.row_number,
                        status="already_committed",
                        exercise_id=r.created_exercise_id,
                    )
                )
                continue

            if r.duplicate_resolution == "skip":
                skipped_count += 1
                r.commit_status = "skipped"
                outcomes.append(
                    CommitRowOutcome(
                        row_id=r.id,
                        row_number=r.row_number,
                        status="skipped",
                    )
                )
                continue

            try:
                ex, outcome_str = await cls.commit_row(db, r, actor_id=actor_id)
                if outcome_str == "committed" and ex:
                    committed_count += 1
                    outcomes.append(
                        CommitRowOutcome(
                            row_id=r.id,
                            row_number=r.row_number,
                            status="committed",
                            exercise_id=ex.id,
                        )
                    )
                elif outcome_str == "already_committed":
                    already_committed_count += 1
                    outcomes.append(
                        CommitRowOutcome(
                            row_id=r.id,
                            row_number=r.row_number,
                            status="already_committed",
                            exercise_id=ex.id if ex else None,
                        )
                    )
                elif outcome_str == "skipped":
                    skipped_count += 1
                    outcomes.append(
                        CommitRowOutcome(
                            row_id=r.id,
                            row_number=r.row_number,
                            status="skipped",
                        )
                    )
            except (ValueError, TypeError, KeyError, AppException, SQLAlchemyError) as exc:
                failed_count += 1
                err_dict = {
                    "code": getattr(exc, "code", "COMMIT_FAILED"),
                    "message": getattr(exc, "message", str(exc)),
                }
                r.commit_status = "failed"
                r.commit_error = err_dict
                await db.flush()
                outcomes.append(
                    CommitRowOutcome(
                        row_id=r.id,
                        row_number=r.row_number,
                        status="failed",
                        error=err_dict,
                    )
                )

        # Update job stats
        total_committed_stmt = select(func.count(ExerciseImportRow.id)).where(
            ExerciseImportRow.job_id == job_id,
            ExerciseImportRow.commit_status == "committed",
        )
        total_committed_in_job = (await db.scalar(total_committed_stmt)) or 0
        job.committed_rows = total_committed_in_job

        # Derive final job state
        all_rows_stmt = select(ExerciseImportRow.commit_status).where(
            ExerciseImportRow.job_id == job_id
        )
        all_statuses = set((await db.execute(all_rows_stmt)).scalars().all())

        if all_statuses.issubset({"committed", "skipped"}):
            job.status = "committed"
        elif "committed" in all_statuses and (
            "failed" in all_statuses or "uncommitted" in all_statuses
        ):
            job.status = "partially_committed"
        elif "failed" in all_statuses and "committed" not in all_statuses:
            job.status = "failed"
        else:
            job.status = "ready_to_commit"

        await db.commit()

        return JobCommitResponse(
            job_id=job_id,
            job_status=job.status,
            total_processed=len(rows),
            committed_count=committed_count,
            skipped_count=skipped_count,
            failed_count=failed_count,
            already_committed_count=already_committed_count,
            outcomes=outcomes,
        )

    @classmethod
    async def commit_arbitrary_rows(
        cls,
        db: AsyncSession,
        row_ids: list[uuid.UUID],
        actor_id: uuid.UUID | None = None,
    ) -> RowsCommitResponse:
        """Atomic batch commit of selected staging rows across any lots into unpublished Exercise drafts."""
        stmt = (
            select(ExerciseImportRow)
            .where(ExerciseImportRow.id.in_(row_ids))
            .order_by(ExerciseImportRow.created_at.asc(), ExerciseImportRow.row_number.asc())
        )
        if db.bind and db.bind.dialect.name == "postgresql":
            stmt = stmt.with_for_update(skip_locked=True)

        rows = list((await db.execute(stmt)).scalars().all())

        outcomes: list[CommitRowOutcome] = []
        committed = 0
        skipped = 0
        failed = 0
        already = 0
        affected_job_ids: set[uuid.UUID] = set()

        for r in rows:
            affected_job_ids.add(r.job_id)
            if r.commit_status == "committed" and r.created_exercise_id:
                already += 1
                outcomes.append(
                    CommitRowOutcome(
                        row_id=r.id,
                        row_number=r.row_number,
                        status="already_committed",
                        exercise_id=r.created_exercise_id,
                    )
                )
                continue

            try:
                ex, outcome_status = await cls.commit_row(db, r, actor_id=actor_id)
                if outcome_status == "committed":
                    committed += 1
                    outcomes.append(
                        CommitRowOutcome(
                            row_id=r.id,
                            row_number=r.row_number,
                            status="committed",
                            exercise_id=ex.id if ex else None,
                        )
                    )
                elif outcome_status == "skipped":
                    skipped += 1
                    outcomes.append(
                        CommitRowOutcome(
                            row_id=r.id,
                            row_number=r.row_number,
                            status="skipped",
                        )
                    )
                else:
                    already += 1
                    outcomes.append(
                        CommitRowOutcome(
                            row_id=r.id,
                            row_number=r.row_number,
                            status="already_committed",
                            exercise_id=ex.id if ex else None,
                        )
                    )
            except (ValueError, TypeError, KeyError, AppException, SQLAlchemyError) as e:
                failed += 1
                err_dict = {"message": str(e)}
                r.commit_status = "failed"
                r.commit_error = err_dict
                outcomes.append(
                    CommitRowOutcome(
                        row_id=r.id,
                        row_number=r.row_number,
                        status="failed",
                        error=err_dict,
                    )
                )

        # Update stats on all affected jobs
        for jid in affected_job_ids:
            job = await db.get(ExerciseImportJob, jid)
            if job:
                committed_in_job = (
                    await db.scalar(
                        select(func.count(ExerciseImportRow.id)).where(
                            ExerciseImportRow.job_id == jid,
                            ExerciseImportRow.commit_status == "committed",
                        )
                    )
                ) or 0
                job.committed_rows = committed_in_job
                if job.committed_rows >= job.valid_rows and job.valid_rows > 0:
                    job.status = "committed"
                elif job.committed_rows > 0:
                    job.status = "partially_committed"

        await db.commit()

        return RowsCommitResponse(
            total_processed=len(rows),
            committed_count=committed,
            skipped_count=skipped,
            failed_count=failed,
            already_committed_count=already,
            outcomes=outcomes,
        )
