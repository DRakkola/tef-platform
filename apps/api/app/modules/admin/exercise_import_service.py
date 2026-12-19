"""Service for parsing, validating, and staging mass exercise imports."""

from __future__ import annotations

import csv
import io
import json
import uuid
from typing import Any, ClassVar

import structlog
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import AppException
from app.modules.admin.enums import AuditAction
from app.modules.admin.exercise_import_models import ExerciseImportJob, ExerciseImportRow
from app.modules.admin.exercise_import_schemas import (
    SUPPORTED_RESPONSE_TYPE,
    SUPPORTED_SCHEMA_VERSION,
    ExerciseImportItemSchema,
    ValidationErrorDetail,
)
from app.modules.admin.exercise_taxonomy_service import ExerciseTaxonomyService
from app.modules.admin.service import AuditService

logger = structlog.get_logger("tef-api.admin.exercise_import_service")


class ExerciseImportService:
    """Orchestrates file ingestion, deterministic format validation, and isolated staging persistence."""

    MAX_FILE_BYTES: ClassVar[int] = 10 * 1024 * 1024  # 10 MB
    MAX_EXERCISE_COUNT: ClassVar[int] = 500

    @staticmethod
    def _decode_text_bytes(content_bytes: bytes) -> str:
        """Robustly decode raw file bytes across common UTF-8 and legacy encodings."""
        for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
            try:
                return content_bytes.decode(encoding)
            except UnicodeDecodeError:
                continue
        return content_bytes.decode("utf-8", errors="replace")

    @staticmethod
    def _detect_csv_delimiter(decoded: str) -> str:
        """Detect CSV delimiter from the header line."""
        first_line = next((line for line in decoded.splitlines() if line.strip()), "")
        if not first_line:
            return ","
        try:
            dialect = csv.Sniffer().sniff(first_line, delimiters=",;\t")
            return dialect.delimiter
        except csv.Error:
            if first_line.count(";") > first_line.count(","):
                return ";"
            if first_line.count("\t") > first_line.count(","):
                return "\t"
            return ","

    @classmethod
    def _detect_file_format(cls, filename: str, content_bytes: bytes) -> str:
        """Detect file format from filename extension or content inspection."""
        ext = filename.lower().split(".")[-1] if "." in filename else ""
        if ext in ("json", "csv"):
            return ext

        # Content sniffing fallback
        stripped = content_bytes.strip()
        if stripped.startswith((b"{", b"[")):
            return "json"
        if b"," in stripped or b";" in stripped or b"\t" in stripped:
            return "csv"

        raise AppException(
            message=f"Format de fichier non supporté (extension : '.{ext}'). Formats acceptés : JSON, CSV.",
            code="UNSUPPORTED_FORMAT",
            status_code=422,
        )

    @classmethod
    async def parse_and_stage_file(
        cls,
        db: AsyncSession,
        content_bytes: bytes,
        filename: str,
        actor_id: uuid.UUID,
    ) -> ExerciseImportJob:
        """Parses uploaded JSON/CSV file, deterministically validates rows, and stages records."""
        # 1. Size constraint
        if len(content_bytes) > cls.MAX_FILE_BYTES:
            raise AppException(
                message=f"Le fichier dépasse la taille maximale autorisée de {cls.MAX_FILE_BYTES // (1024 * 1024)} Mo.",
                code="FILE_TOO_LARGE",
                status_code=413,
            )

        if not content_bytes or len(content_bytes.strip()) == 0:
            raise AppException(
                message="Le fichier est vide.",
                code="EMPTY_FILE",
                status_code=422,
            )

        # 2. Format detection
        file_format = cls._detect_file_format(filename, content_bytes)
        decoded = cls._decode_text_bytes(content_bytes)

        raw_items: list[dict[str, Any]] = []
        import_metadata: dict[str, Any] = {}
        schema_version = SUPPORTED_SCHEMA_VERSION

        # 3. Format parsing
        if file_format == "json":
            try:
                data = json.loads(decoded)
            except (ValueError, TypeError) as e:
                raise AppException(
                    message=f"Format JSON invalide : {e!s}",
                    code="INVALID_JSON",
                    status_code=422,
                ) from e

            if isinstance(data, list):
                data = {
                    "schema_version": SUPPORTED_SCHEMA_VERSION,
                    "metadata": {"source": "direct_list"},
                    "exercises": data,
                }
            elif isinstance(data, dict) and "exercises" in data and "schema_version" not in data:
                data["schema_version"] = SUPPORTED_SCHEMA_VERSION

            if not isinstance(data, dict):
                raise AppException(
                    message="Le fichier JSON doit avoir un objet racine contenant 'schema_version' et 'exercises', ou une liste d'exercices.",
                    code="INVALID_STRUCTURE",
                    status_code=422,
                )

            schema_version_input = data.get("schema_version")
            if (
                not schema_version_input
                or str(schema_version_input).strip() != SUPPORTED_SCHEMA_VERSION
            ):
                raise AppException(
                    message=(
                        f"Version de schéma non supportée '{schema_version_input}'. "
                        f"Version attendue : '{SUPPORTED_SCHEMA_VERSION}'."
                    ),
                    code="UNSUPPORTED_SCHEMA_VERSION",
                    status_code=422,
                )
            schema_version = str(schema_version_input).strip()
            import_metadata = data.get("metadata") or {}

            exercises_raw = data.get("exercises")
            if not isinstance(exercises_raw, list):
                raise AppException(
                    message="Le champ 'exercises' doit être une liste.",
                    code="INVALID_STRUCTURE",
                    status_code=422,
                )

            if len(exercises_raw) == 0:
                raise AppException(
                    message="Le fichier JSON ne contient aucun exercice dans la liste 'exercises'.",
                    code="EMPTY_EXERCISE_LIST",
                    status_code=422,
                )

            raw_items = exercises_raw

        elif file_format == "csv":
            delimiter = cls._detect_csv_delimiter(decoded)
            reader = csv.DictReader(io.StringIO(decoded), delimiter=delimiter)

            if not reader.fieldnames:
                raise AppException(
                    message="Le fichier CSV est vide ou ne contient aucun en-tête.",
                    code="EMPTY_FILE",
                    status_code=422,
                )

            normalized_headers = {h.strip().lower(): h for h in reader.fieldnames if h}
            required_columns = {"title", "category", "level", "prompt", "options"}
            missing_cols = [col for col in required_columns if col not in normalized_headers]
            if missing_cols:
                raise AppException(
                    message=f"Colonnes obligatoires manquantes dans l'en-tête CSV : {', '.join(sorted(missing_cols))}.",
                    code="MISSING_CSV_HEADERS",
                    status_code=422,
                )

            for row_dict in reader:
                # Skip whitespace-only lines
                if not any(v is not None and str(v).strip() for v in row_dict.values()):
                    continue
                # Normalize keys to lowercase stripped
                clean_row = {k.strip().lower(): v for k, v in row_dict.items() if k is not None}
                raw_items.append(clean_row)

            if len(raw_items) == 0:
                raise AppException(
                    message="Le fichier CSV ne contient aucune ligne de données.",
                    code="EMPTY_FILE",
                    status_code=422,
                )

        # 4. Item count limit
        if len(raw_items) > cls.MAX_EXERCISE_COUNT:
            raise AppException(
                message=(
                    f"Le fichier contient {len(raw_items)} exercices, dépassant la limite "
                    f"maximale autorisée de {cls.MAX_EXERCISE_COUNT}."
                ),
                code="EXERCISE_COUNT_EXCEEDED",
                status_code=422,
            )

        # 5. Initialize Staging Job
        job = ExerciseImportJob(
            created_by_user_id=actor_id,
            file_name=filename,
            file_format=file_format,
            schema_version=schema_version,
            status="staged",
            total_rows=len(raw_items),
            valid_rows=0,
            invalid_rows=0,
            committed_rows=0,
            import_metadata=import_metadata,
        )
        db.add(job)
        await db.flush()

        # 6. Deterministic Row Validation & In-Batch Duplicate Tracking
        seen_external_ids: dict[str, int] = {}
        staged_rows: list[ExerciseImportRow] = []
        valid_count = 0
        invalid_count = 0

        for idx, raw_record in enumerate(raw_items):
            row_number = idx + 1
            errors: list[ValidationErrorDetail] = []
            candidate_payload: dict[str, Any] = {}

            # Prepare Candidate from JSON or CSV
            if file_format == "csv":
                candidate_payload, conversion_errors = cls._parse_csv_row(raw_record)
                errors.extend(conversion_errors)
            else:
                candidate_payload = dict(raw_record) if isinstance(raw_record, dict) else {}

            # Check external_id uniqueness within batch
            ext_id = candidate_payload.get("external_id")
            clean_ext_id: str | None = None
            if ext_id is not None and str(ext_id).strip():
                clean_ext_id = str(ext_id).strip()
                if clean_ext_id in seen_external_ids:
                    first_seen = seen_external_ids[clean_ext_id]
                    errors.append(
                        ValidationErrorDetail(
                            field="external_id",
                            message=f"Identifiant externe dupliqué '{clean_ext_id}' dans ce lot (déjà vu à la ligne {first_seen}).",
                            code="DUPLICATE_EXTERNAL_ID",
                        )
                    )
                else:
                    seen_external_ids[clean_ext_id] = row_number

            # Validate against ExerciseImportItemSchema
            validated_item: ExerciseImportItemSchema | None = None
            if not errors:
                try:
                    validated_item = ExerciseImportItemSchema.model_validate(candidate_payload)
                except ValidationError as val_err:
                    for pyd_err in val_err.errors():
                        field_path = ".".join(str(loc) for loc in pyd_err["loc"])
                        errors.append(
                            ValidationErrorDetail(
                                field=field_path,
                                message=pyd_err["msg"],
                                code=pyd_err["type"],
                            )
                        )
            else:
                # Still run schema validation to capture all remaining field issues
                try:
                    ExerciseImportItemSchema.model_validate(candidate_payload)
                except ValidationError as val_err:
                    for pyd_err in val_err.errors():
                        field_path = ".".join(str(loc) for loc in pyd_err["loc"])
                        errors.append(
                            ValidationErrorDetail(
                                field=field_path,
                                message=pyd_err["msg"],
                                code=pyd_err["type"],
                            )
                        )

            is_valid = len(errors) == 0 and validated_item is not None
            if is_valid and validated_item is not None:
                valid_count += 1
                row_status = "valid"
                normalized_payload = validated_item.model_dump()
            else:
                invalid_count += 1
                row_status = "invalid"
                normalized_payload = None

            staged_row = ExerciseImportRow(
                job_id=job.id,
                row_number=row_number,
                external_id=clean_ext_id,
                raw_payload=raw_record
                if isinstance(raw_record, dict)
                else {"raw": str(raw_record)},
                normalized_payload=normalized_payload,
                validation_status=row_status,
                validation_errors=[err.model_dump() for err in errors],
                taxonomy_status="unverified",
            )
            # Deterministic taxonomy resolution during ingestion
            if is_valid:
                await ExerciseTaxonomyService.resolve_row_taxonomy_deterministic(db, staged_row)
            staged_rows.append(staged_row)
            db.add(staged_row)

        # 7. Update Job Summary
        job.valid_rows = valid_count
        job.invalid_rows = invalid_count
        if invalid_count > 0:
            job.error_summary = {
                "invalid_rows_count": invalid_count,
                "status": "partial_validity" if valid_count > 0 else "all_invalid",
            }

        await db.commit()
        await db.refresh(job)

        # 8. Audit Event
        await AuditService.log_event(
            db=db,
            actor_user_id=actor_id,
            action=AuditAction.CREATE,
            entity_type="exercise_import_job",
            entity_id=job.id,
            payload={
                "file_name": job.file_name,
                "file_format": job.file_format,
                "total_rows": job.total_rows,
                "valid_rows": job.valid_rows,
                "invalid_rows": job.invalid_rows,
            },
        )

        logger.info(
            "exercise_import_staged",
            job_id=str(job.id),
            total=job.total_rows,
            valid=job.valid_rows,
            invalid=job.invalid_rows,
        )

        return job

    @classmethod
    def _parse_csv_row(
        cls, row: dict[str, Any]
    ) -> tuple[dict[str, Any], list[ValidationErrorDetail]]:
        """Normalizes a CSV row into candidate dictionary and validates embedded JSON cells."""
        errors: list[ValidationErrorDetail] = []
        candidate: dict[str, Any] = {}

        def _get_str(col: str) -> str | None:
            val = row.get(col)
            if val is None:
                return None
            s = str(val).strip()
            return s if s else None

        candidate["external_id"] = _get_str("external_id")
        candidate["title"] = _get_str("title") or ""
        candidate["domain"] = _get_str("domain") or _get_str("category") or ""
        candidate["category"] = _get_str("category") or _get_str("domain") or ""
        candidate["level"] = _get_str("level") or ""
        candidate["prompt"] = _get_str("prompt") or ""
        candidate["instructions"] = _get_str("instructions")
        candidate["passage_text"] = _get_str("passage_text")
        candidate["media_url"] = _get_str("media_url")
        candidate["explanation"] = _get_str("explanation")

        resp_type_val = _get_str("response_type")
        candidate["response_type"] = resp_type_val or SUPPORTED_RESPONSE_TYPE

        # Parse difficulty
        diff_str = _get_str("difficulty")
        if diff_str:
            try:
                candidate["difficulty"] = int(diff_str)
            except ValueError:
                errors.append(
                    ValidationErrorDetail(
                        field="difficulty",
                        message="La difficulté doit être un nombre entier entre 1 et 5.",
                        code="invalid_integer",
                    )
                )
        else:
            candidate["difficulty"] = 3

        # Parse points
        points_str = _get_str("points")
        if points_str:
            try:
                candidate["points"] = int(points_str)
            except ValueError:
                errors.append(
                    ValidationErrorDetail(
                        field="points",
                        message="Les points doivent être un nombre entier supérieur ou égal à 1.",
                        code="invalid_integer",
                    )
                )
        else:
            candidate["points"] = 1

        # Parse options JSON cell
        options_raw = _get_str("options")
        if not options_raw:
            errors.append(
                ValidationErrorDetail(
                    field="options",
                    message="La colonne 'options' est obligatoire et doit contenir un tableau JSON d'options.",
                    code="missing_options",
                )
            )
            candidate["options"] = []
        else:
            try:
                parsed_opts = json.loads(options_raw)
                if not isinstance(parsed_opts, list):
                    errors.append(
                        ValidationErrorDetail(
                            field="options",
                            message="La colonne 'options' doit être une liste JSON d'options.",
                            code="invalid_options_type",
                        )
                    )
                    candidate["options"] = []
                else:
                    candidate["options"] = parsed_opts
            except (ValueError, TypeError) as e:
                errors.append(
                    ValidationErrorDetail(
                        field="options",
                        message=f"Impossible de parser la colonne 'options' en JSON : {e!s}",
                        code="invalid_json_options",
                    )
                )
                candidate["options"] = []

        # Parse taxonomy JSON cell or individual columns
        taxonomy_raw = _get_str("taxonomy")
        if taxonomy_raw:
            try:
                parsed_tax = json.loads(taxonomy_raw)
                if isinstance(parsed_tax, dict):
                    candidate["taxonomy"] = parsed_tax
                else:
                    candidate["taxonomy"] = None
            except ValueError, TypeError:
                candidate["taxonomy"] = None
        else:
            primary = _get_str("primary_skill")
            sub = _get_str("subskill")
            if primary or sub:
                candidate["taxonomy"] = {
                    "primary_skill": primary,
                    "subskill": sub,
                }

        return candidate, errors

    @classmethod
    async def get_import_job(cls, db: AsyncSession, job_id: uuid.UUID) -> ExerciseImportJob:
        """Fetch import job metadata by ID."""
        stmt = select(ExerciseImportJob).where(ExerciseImportJob.id == job_id)
        job = (await db.execute(stmt)).scalar_one_or_none()
        if not job:
            raise AppException(
                message=f"Job d'importation introuvable : {job_id}",
                code="NOT_FOUND",
                status_code=404,
            )
        return job

    @classmethod
    async def list_import_jobs(
        cls,
        db: AsyncSession,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[ExerciseImportJob], int]:
        """List import jobs with pagination."""
        count_stmt = select(func.count(ExerciseImportJob.id))
        total = (await db.execute(count_stmt)).scalar() or 0

        offset = (page - 1) * page_size
        stmt = (
            select(ExerciseImportJob)
            .order_by(ExerciseImportJob.created_at.desc())
            .offset(offset)
            .limit(page_size)
        )
        jobs = list((await db.execute(stmt)).scalars().all())
        return jobs, total

    @classmethod
    async def list_staged_rows(
        cls,
        db: AsyncSession,
        job_id: uuid.UUID | None = None,
        validation_status: str | None = None,
        duplicate_status: str | None = None,
        commit_status: str | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[ExerciseImportRow], int]:
        """Fetch staged rows across all jobs or for a specific import job."""
        base_filter = []
        if job_id is not None:
            await cls.get_import_job(db, job_id)
            base_filter.append(ExerciseImportRow.job_id == job_id)

        if validation_status:
            base_filter.append(ExerciseImportRow.validation_status == validation_status)
        if duplicate_status:
            base_filter.append(ExerciseImportRow.duplicate_status == duplicate_status)
        if commit_status:
            base_filter.append(ExerciseImportRow.commit_status == commit_status)

        count_stmt = select(func.count(ExerciseImportRow.id))
        if base_filter:
            count_stmt = count_stmt.where(*base_filter)
        total = (await db.execute(count_stmt)).scalar() or 0

        offset = (page - 1) * page_size
        order_criteria = (
            [ExerciseImportRow.row_number.asc()]
            if job_id is not None
            else [ExerciseImportRow.created_at.desc(), ExerciseImportRow.row_number.asc()]
        )
        stmt = (
            select(ExerciseImportRow)
            .options(
                selectinload(ExerciseImportRow.job),
                selectinload(ExerciseImportRow.resolved_skill),
                selectinload(ExerciseImportRow.resolved_subskill),
            )
            .order_by(*order_criteria)
            .offset(offset)
            .limit(page_size)
        )
        if base_filter:
            stmt = stmt.where(*base_filter)
        rows = list((await db.execute(stmt)).scalars().all())
        return rows, total

    @classmethod
    async def delete_staged_row(cls, db: AsyncSession, row_id: uuid.UUID) -> dict[str, Any]:
        """Delete a single staged row, updating parent job counters and auto-purging empty parent jobs."""
        stmt = (
            select(ExerciseImportRow)
            .where(ExerciseImportRow.id == row_id)
            .options(selectinload(ExerciseImportRow.job))
        )
        row = (await db.execute(stmt)).scalar_one_or_none()
        if not row:
            raise AppException(
                message="Question introuvable dans le staging.",
                code="ROW_NOT_FOUND",
                status_code=404,
            )

        job = row.job
        # Decrement parent job counters
        if job:
            job.total_rows = max(0, job.total_rows - 1)
            if row.validation_status == "valid":
                job.valid_rows = max(0, job.valid_rows - 1)
            elif row.validation_status == "invalid":
                job.invalid_rows = max(0, job.invalid_rows - 1)
            if row.commit_status == "committed":
                job.committed_rows = max(0, job.committed_rows - 1)

        await db.delete(row)
        await db.flush()

        parent_job_deleted = False
        remaining_count = 0
        if job:
            remaining_stmt = select(func.count(ExerciseImportRow.id)).where(
                ExerciseImportRow.job_id == job.id
            )
            remaining_count = (await db.execute(remaining_stmt)).scalar() or 0
            if remaining_count == 0:
                await db.delete(job)
                parent_job_deleted = True

        await db.commit()
        return {
            "message": "Question supprimée du staging avec succès.",
            "row_id": row_id,
            "parent_job_deleted": parent_job_deleted,
            "remaining_rows_in_job": remaining_count,
        }

    @classmethod
    async def delete_staged_rows_batch(
        cls, db: AsyncSession, row_ids: list[uuid.UUID]
    ) -> dict[str, Any]:
        """Batch-delete multiple staged rows, updating affected parent jobs and auto-purging empty lots."""
        if not row_ids:
            return {
                "message": "Aucune question spécifiée pour la suppression.",
                "deleted_count": 0,
                "deleted_row_ids": [],
                "auto_deleted_jobs": [],
            }

        stmt = (
            select(ExerciseImportRow)
            .where(ExerciseImportRow.id.in_(row_ids))
            .options(selectinload(ExerciseImportRow.job))
        )
        rows = list((await db.execute(stmt)).scalars().all())
        if not rows:
            raise AppException(
                message="Aucune des questions spécifiées n'a été trouvée.",
                code="ROWS_NOT_FOUND",
                status_code=404,
            )

        # Track affected parent jobs to update counters
        affected_jobs: dict[uuid.UUID, ExerciseImportJob] = {}
        for r in rows:
            if r.job:
                job = r.job
                affected_jobs[job.id] = job
                job.total_rows = max(0, job.total_rows - 1)
                if r.validation_status == "valid":
                    job.valid_rows = max(0, job.valid_rows - 1)
                elif r.validation_status == "invalid":
                    job.invalid_rows = max(0, job.invalid_rows - 1)
                if r.commit_status == "committed":
                    job.committed_rows = max(0, job.committed_rows - 1)

            await db.delete(r)

        await db.flush()

        # Check which parent jobs are now empty and auto-purge them
        auto_deleted_jobs: list[uuid.UUID] = []
        for job_id, job in affected_jobs.items():
            remaining_stmt = select(func.count(ExerciseImportRow.id)).where(
                ExerciseImportRow.job_id == job_id
            )
            remaining_count = (await db.execute(remaining_stmt)).scalar() or 0
            if remaining_count == 0:
                await db.delete(job)
                auto_deleted_jobs.append(job_id)

        await db.commit()
        return {
            "message": f"{len(rows)} question(s) supprimée(s) du staging.",
            "deleted_count": len(rows),
            "deleted_row_ids": [r.id for r in rows],
            "auto_deleted_jobs": auto_deleted_jobs,
        }

    @classmethod
    async def delete_import_job(cls, db: AsyncSession, job_id: uuid.UUID) -> dict[str, Any]:
        """Delete an entire import lot and cascade-delete all its child staged rows."""
        job = await cls.get_import_job(db, job_id)
        deleted_count = job.total_rows

        await db.delete(job)
        await db.commit()
        return {
            "message": "Lot d'importation et questions associées supprimés.",
            "job_id": job_id,
            "deleted_rows_count": deleted_count,
        }
