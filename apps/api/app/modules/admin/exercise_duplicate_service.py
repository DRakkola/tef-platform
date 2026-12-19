"""Service for deterministic content deduplication, version-aware historical comparisons,
and administrator resolution of staged import exercises.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
import uuid
from typing import Any

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import AppException
from app.modules.admin.exercise_import_models import (
    ExerciseImportJob,
    ExerciseImportRow,
)
from app.modules.admin.models import ExerciseVersion
from app.modules.admin.service import AuditService
from app.modules.learning.models import Exercise

logger = structlog.get_logger(__name__)


class ExerciseDuplicateService:
    """Deterministic deduplication and similarity engine for exercise drills."""

    FINGERPRINT_VERSION = "v1"

    @classmethod
    def normalize_text(cls, text: str | None) -> str:
        """Standardize unicode normalization and whitespace collapsing without destroying semantic tokens."""
        if not text:
            return ""
        norm = unicodedata.normalize("NFKC", str(text))
        norm = re.sub(r"\s+", " ", norm).strip()
        return norm

    @classmethod
    def compute_exercise_fingerprint(
        cls,
        prompt: str,
        passage_text: str | None,
        response_type: str,
        options: list[dict[str, Any]],
        category: str,
        level: str,
    ) -> tuple[str, str]:
        """Compute versioned content fingerprint (v1:sha256) and prompt key for similarity warnings.

        Returns:
            (content_hash, prompt_key)
        """
        norm_prompt = cls.normalize_text(prompt)
        norm_passage = cls.normalize_text(passage_text)
        norm_response_type = cls.normalize_text(response_type).lower()
        norm_category = cls.normalize_text(category).lower()
        norm_level = cls.normalize_text(level).upper()

        norm_options: list[dict[str, Any]] = []
        for opt in options:
            content = cls.normalize_text(opt.get("content") or opt.get("text") or "")
            is_corr = bool(opt.get("is_correct", False))
            norm_options.append({"content": content, "is_correct": is_corr})

        # Sort options deterministically to be invariant to option presentation order
        norm_options.sort(key=lambda o: (o["content"], o["is_correct"]))

        canonical_dict = {
            "v": 1,
            "category": norm_category,
            "level": norm_level,
            "options": norm_options,
            "passage": norm_passage,
            "prompt": norm_prompt,
            "response_type": norm_response_type,
        }
        canonical_bytes = json.dumps(
            canonical_dict,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        ).encode("utf-8")

        content_hash = f"{cls.FINGERPRINT_VERSION}:{hashlib.sha256(canonical_bytes).hexdigest()}"
        prompt_bytes = f"{norm_prompt}||{norm_passage}".encode()
        prompt_key = f"prompt_v1:{hashlib.sha256(prompt_bytes).hexdigest()}"

        return content_hash, prompt_key

    @classmethod
    async def detect_duplicates_for_row(
        cls,
        db: AsyncSession,
        row: ExerciseImportRow,
        in_batch_rows: list[ExerciseImportRow] | None = None,
    ) -> ExerciseImportRow:
        """Evaluate a single staged row against in-batch peers, historical versions, and existing exercises."""
        payload = row.normalized_payload or {}
        if not payload or not payload.get("prompt"):
            row.duplicate_status = "not_checked"
            return row

        content_hash, prompt_key = cls.compute_exercise_fingerprint(
            prompt=payload.get("prompt", ""),
            passage_text=payload.get("passage_text"),
            response_type=payload.get("response_type", "single_choice"),
            options=payload.get("options", []),
            category=payload.get("category", ""),
            level=payload.get("level", ""),
        )
        row.content_hash = content_hash
        matches: list[dict[str, Any]] = []

        # 1. In-batch comparisons (same job)
        other_batch_rows = in_batch_rows
        if other_batch_rows is None:
            stmt = select(ExerciseImportRow).where(
                ExerciseImportRow.job_id == row.job_id,
                ExerciseImportRow.id != row.id,
            )
            other_batch_rows = list((await db.execute(stmt)).scalars().all())

        for peer in other_batch_rows:
            if peer.id == row.id:
                continue
            peer_payload = peer.normalized_payload or {}
            if not peer_payload.get("prompt"):
                continue

            peer_hash = peer.content_hash
            peer_prompt_key = None
            if not peer_hash:
                peer_hash, peer_prompt_key = cls.compute_exercise_fingerprint(
                    prompt=peer_payload.get("prompt", ""),
                    passage_text=peer_payload.get("passage_text"),
                    response_type=peer_payload.get("response_type", "single_choice"),
                    options=peer_payload.get("options", []),
                    category=peer_payload.get("category", ""),
                    level=peer_payload.get("level", ""),
                )
                peer.content_hash = peer_hash
            else:
                _, peer_prompt_key = cls.compute_exercise_fingerprint(
                    prompt=peer_payload.get("prompt", ""),
                    passage_text=peer_payload.get("passage_text"),
                    response_type=peer_payload.get("response_type", "single_choice"),
                    options=peer_payload.get("options", []),
                    category=peer_payload.get("category", ""),
                    level=peer_payload.get("level", ""),
                )

            if peer_hash == content_hash:
                matches.append(
                    {
                        "type": "exact_duplicate",
                        "source": "in_batch_row",
                        "row_number": peer.row_number,
                        "row_id": str(peer.id),
                        "reason": f"Doublon exact avec la ligne {peer.row_number} du même lot.",
                    }
                )
            elif peer_prompt_key == prompt_key:
                matches.append(
                    {
                        "type": "similar_warning",
                        "source": "in_batch_row",
                        "row_number": peer.row_number,
                        "row_id": str(peer.id),
                        "reason": f"Consigne identique à la ligne {peer.row_number} mais options ou niveau différents.",
                    }
                )

        # 2. Existing Canonical Exercises (drafts and published)
        norm_cat = cls.normalize_text(payload.get("category", "")).lower()
        ex_stmt = select(Exercise)
        if norm_cat:
            ex_stmt = ex_stmt.where(Exercise.category == norm_cat)
        existing_exercises = list((await db.execute(ex_stmt)).scalars().all())

        for ex in existing_exercises:
            ex_hash, ex_prompt_key = cls.compute_exercise_fingerprint(
                prompt=ex.prompt,
                passage_text=ex.passage_text,
                response_type=ex.response_type,
                options=ex.options_payload,
                category=ex.category.value if hasattr(ex.category, "value") else str(ex.category),
                level=ex.level,
            )
            if ex_hash == content_hash:
                matches.append(
                    {
                        "type": "exact_duplicate",
                        "source": "existing_exercise",
                        "exercise_id": str(ex.id),
                        "exercise_title": ex.title,
                        "exercise_status": ex.status,
                        "version": ex.version,
                        "is_published": ex.is_published,
                        "reason": f"Doublon exact avec l'exercice existant '{ex.title}' ({ex.status}, v{ex.version}).",
                    }
                )
            elif ex_prompt_key == prompt_key:
                matches.append(
                    {
                        "type": "similar_warning",
                        "source": "existing_exercise",
                        "exercise_id": str(ex.id),
                        "exercise_title": ex.title,
                        "exercise_status": ex.status,
                        "version": ex.version,
                        "is_published": ex.is_published,
                        "reason": f"Consigne identique à l'exercice existant '{ex.title}' mais options ou niveau différents.",
                    }
                )

        # 3. Historical Exercise Versions
        ev_stmt = select(ExerciseVersion)
        if norm_cat:
            ev_stmt = ev_stmt.where(ExerciseVersion.category == norm_cat)
        historical_versions = list((await db.execute(ev_stmt)).scalars().all())

        for ev in historical_versions:
            # Skip if this version's exercise was already matched as active
            if any(
                m.get("exercise_id") == str(ev.exercise_id) and m.get("version") == ev.version
                for m in matches
            ):
                continue

            ev_hash, ev_prompt_key = cls.compute_exercise_fingerprint(
                prompt=ev.prompt,
                passage_text=ev.passage_text,
                response_type=ev.response_type,
                options=ev.options_payload,
                category=ev.category,
                level=ev.level,
            )
            if ev_hash == content_hash:
                matches.append(
                    {
                        "type": "exact_duplicate",
                        "source": "historical_version",
                        "exercise_id": str(ev.exercise_id),
                        "exercise_title": ev.title,
                        "version": ev.version,
                        "reason": f"Doublon exact avec la version historique v{ev.version} de l'exercice '{ev.title}'.",
                    }
                )
            elif ev_prompt_key == prompt_key:
                matches.append(
                    {
                        "type": "similar_warning",
                        "source": "historical_version",
                        "exercise_id": str(ev.exercise_id),
                        "exercise_title": ev.title,
                        "version": ev.version,
                        "reason": f"Consigne identique à la version historique v{ev.version} de l'exercice '{ev.title}'.",
                    }
                )

        row.duplicate_matches = matches

        # Determine status unless already resolved
        if row.duplicate_resolution:
            row.duplicate_status = "resolved"
        elif any(m["type"] == "exact_duplicate" for m in matches):
            row.duplicate_status = "exact_duplicate"
        elif any(m["type"] == "similar_warning" for m in matches):
            row.duplicate_status = "similar_warning"
        else:
            row.duplicate_status = "unique"

        return row

    @classmethod
    async def detect_duplicates_for_job(
        cls,
        db: AsyncSession,
        job_id: uuid.UUID,
    ) -> ExerciseImportJob:
        """Scan all valid rows in an import job, populate fingerprints and update duplicate summary."""
        job_stmt = (
            select(ExerciseImportJob)
            .options(selectinload(ExerciseImportJob.rows))
            .where(ExerciseImportJob.id == job_id)
        )
        job = (await db.execute(job_stmt)).scalar_one_or_none()
        if not job:
            raise AppException(
                message="Job d'import introuvable.", code="NOT_FOUND", status_code=404
            )

        rows = list(job.rows)
        for r in rows:
            if r.validation_status == "valid":
                await cls.detect_duplicates_for_row(db, r, in_batch_rows=rows)

        # Calculate duplicate summary
        unique_count = sum(1 for r in rows if r.duplicate_status == "unique")
        exact_dup_count = sum(1 for r in rows if r.duplicate_status == "exact_duplicate")
        similar_count = sum(1 for r in rows if r.duplicate_status == "similar_warning")
        resolved_count = sum(1 for r in rows if r.duplicate_status == "resolved")

        job.duplicate_summary = {
            "total_rows": len(rows),
            "unique_rows": unique_count,
            "exact_duplicates": exact_dup_count,
            "similar_warnings": similar_count,
            "resolved_rows": resolved_count,
        }

        # Progress job status if ready
        if job.status == "staged" and job.valid_rows > 0:
            job.status = "ready_to_commit"

        await db.flush()
        return job

    @classmethod
    async def resolve_row_duplicate(
        cls,
        db: AsyncSession,
        row_id: uuid.UUID,
        resolution: str,
        actor_id: uuid.UUID | None = None,
        notes: str | None = None,
    ) -> ExerciseImportRow:
        """Persist explicit administrator duplicate resolution (keep_as_new or skip)."""
        action = resolution.strip().lower()
        if action not in ("keep_as_new", "skip"):
            raise AppException(
                message="Résolution de doublon invalide. Utilisez 'keep_as_new' ou 'skip'.",
                code="INVALID_RESOLUTION",
                status_code=400,
            )

        stmt = select(ExerciseImportRow).where(ExerciseImportRow.id == row_id)
        row = (await db.execute(stmt)).scalar_one_or_none()
        if not row:
            raise AppException(
                message="Ligne d'import introuvable.", code="NOT_FOUND", status_code=404
            )

        row.duplicate_resolution = action
        row.duplicate_status = "resolved"

        if action == "skip":
            row.commit_status = "skipped"
        elif action == "keep_as_new" and row.commit_status == "skipped":
            row.commit_status = "uncommitted"

        await db.flush()

        await AuditService.log_event(
            db=db,
            actor_user_id=actor_id,
            action="content.exercise_import.duplicate_resolved",
            entity_type="exercise_import_row",
            entity_id=row.id,
            payload={
                "job_id": str(row.job_id),
                "row_number": row.row_number,
                "resolution": action,
                "notes": notes,
                "previous_matches_count": len(row.duplicate_matches),
            },
        )
        return row
