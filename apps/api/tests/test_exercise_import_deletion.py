"""Comprehensive tests for deleting questions and lots from Exercise Import Staging.

Verifies:
1. Single staged question deletion with parent job counter decrements.
2. Automatic empty-lot cleanup when all rows of a job are deleted.
3. Multi-row batch deletion across multiple lots with auto-purge of empty lots.
4. Full lot deletion with cascade removal of all its child staged rows.
5. Deletion preserves canonical exercises in the exercise bank if already committed.
6. 404 error handling for non-existent rows/jobs.
7. Role-based access control (RBAC): students cannot delete staged items.
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.modules.admin.exercise_import_models import ExerciseImportJob, ExerciseImportRow
from app.modules.learning.models import Exercise
from app.modules.users.models import User, UserRole


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
async def admin_user(db_session: AsyncSession) -> User:
    user = User(
        email=f"admin_del_{uuid.uuid4().hex[:8]}@example.com",
        password_hash=hash_password("AdminPass123!"),
        role=UserRole.ADMIN,
        is_active=True,
        is_verified=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest.fixture
def admin_headers(admin_user: User) -> dict[str, str]:
    token = create_access_token(admin_user.id, admin_user.role.value)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
async def student_user(db_session: AsyncSession) -> User:
    user = User(
        email=f"student_del_{uuid.uuid4().hex[:8]}@example.com",
        password_hash=hash_password("StudentPass123!"),
        role=UserRole.STUDENT,
        is_active=True,
        is_verified=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest.fixture
def student_headers(student_user: User) -> dict[str, str]:
    token = create_access_token(student_user.id, student_user.role.value)
    return {"Authorization": f"Bearer {token}"}


async def _create_job_with_rows(
    db: AsyncSession,
    user_id: uuid.UUID,
    filename: str,
    row_count: int,
) -> tuple[ExerciseImportJob, list[ExerciseImportRow]]:
    job = ExerciseImportJob(
        created_by_user_id=user_id,
        file_name=filename,
        file_format="json",
        schema_version="tef.exercise.import.v1",
        status="staged",
        total_rows=row_count,
        valid_rows=row_count,
        invalid_rows=0,
        committed_rows=0,
    )
    db.add(job)
    await db.flush()

    rows: list[ExerciseImportRow] = []
    for i in range(1, row_count + 1):
        row = ExerciseImportRow(
            job_id=job.id,
            row_number=i,
            external_id=f"DEL-{filename[:4]}-{i:03d}",
            raw_payload={
                "title": f"Question {i} de {filename}",
                "prompt": f"Texte de prompt pour la question {i}.",
                "domain": "reading",
                "level": "B2",
            },
            validation_status="valid",
            validation_errors=[],
            taxonomy_status="unverified",
            commit_status="uncommitted",
        )
        db.add(row)
        rows.append(row)

    await db.commit()
    await db.refresh(job)
    for r in rows:
        await db.refresh(r)
    return job, rows


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_delete_single_staged_row(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    admin_headers: dict[str, str],
) -> None:
    job, rows = await _create_job_with_rows(
        db_session, admin_user.id, "batch_test_single.json", 2
    )
    row_to_delete = rows[0]
    row_to_keep = rows[1]

    resp = await client.delete(
        f"/api/v1/admin/content/exercises/import/rows/{row_to_delete.id}",
        headers=admin_headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["row_id"] == str(row_to_delete.id)
    assert data["parent_job_deleted"] is False
    assert data["remaining_rows_in_job"] == 1

    # Verify row_to_delete is gone
    check_stmt = select(ExerciseImportRow).where(ExerciseImportRow.id == row_to_delete.id)
    assert (await db_session.execute(check_stmt)).scalar_one_or_none() is None

    # Verify row_to_keep still exists
    keep_stmt = select(ExerciseImportRow).where(ExerciseImportRow.id == row_to_keep.id)
    assert (await db_session.execute(keep_stmt)).scalar_one_or_none() is not None

    # Verify job counters updated
    await db_session.refresh(job)
    assert job.total_rows == 1
    assert job.valid_rows == 1


@pytest.mark.asyncio
async def test_auto_delete_empty_parent_job_on_last_row(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    admin_headers: dict[str, str],
) -> None:
    job, rows = await _create_job_with_rows(
        db_session, admin_user.id, "batch_single_row.json", 1
    )
    only_row = rows[0]

    resp = await client.delete(
        f"/api/v1/admin/content/exercises/import/rows/{only_row.id}",
        headers=admin_headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["parent_job_deleted"] is True
    assert data["remaining_rows_in_job"] == 0

    # Verify job was automatically deleted
    job_stmt = select(ExerciseImportJob).where(ExerciseImportJob.id == job.id)
    assert (await db_session.execute(job_stmt)).scalar_one_or_none() is None


@pytest.mark.asyncio
async def test_batch_delete_staged_rows_across_lots(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    admin_headers: dict[str, str],
) -> None:
    job_a, rows_a = await _create_job_with_rows(
        db_session, admin_user.id, "lot_a.json", 2
    )
    job_b, rows_b = await _create_job_with_rows(
        db_session, admin_user.id, "lot_b.json", 1
    )

    # Delete 1 row from lot_a and all rows (1) from lot_b
    target_ids = [str(rows_a[0].id), str(rows_b[0].id)]

    resp = await client.post(
        "/api/v1/admin/content/exercises/import/rows/batch-delete",
        headers=admin_headers,
        json={"row_ids": target_ids},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["deleted_count"] == 2
    assert str(rows_a[0].id) in data["deleted_row_ids"]
    assert str(rows_b[0].id) in data["deleted_row_ids"]
    assert str(job_b.id) in data["auto_deleted_jobs"]
    assert str(job_a.id) not in data["auto_deleted_jobs"]

    # Verify job_a still exists with 1 row
    await db_session.refresh(job_a)
    assert job_a.total_rows == 1

    # Verify job_b is completely purged
    job_b_stmt = select(ExerciseImportJob).where(ExerciseImportJob.id == job_b.id)
    assert (await db_session.execute(job_b_stmt)).scalar_one_or_none() is None


@pytest.mark.asyncio
async def test_delete_entire_import_job_cascades(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    admin_headers: dict[str, str],
) -> None:
    job, rows = await _create_job_with_rows(
        db_session, admin_user.id, "lot_to_purge.json", 3
    )

    resp = await client.delete(
        f"/api/v1/admin/content/exercises/import/jobs/{job.id}",
        headers=admin_headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["job_id"] == str(job.id)
    assert data["deleted_rows_count"] == 3

    # Verify job is deleted
    job_stmt = select(ExerciseImportJob).where(ExerciseImportJob.id == job.id)
    assert (await db_session.execute(job_stmt)).scalar_one_or_none() is None

    # Verify all 3 child rows were cascade deleted
    rows_stmt = select(ExerciseImportRow).where(
        ExerciseImportRow.id.in_([r.id for r in rows])
    )
    assert len(list((await db_session.execute(rows_stmt)).scalars().all())) == 0


@pytest.mark.asyncio
async def test_deletion_preserves_created_canonical_exercises(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    admin_headers: dict[str, str],
) -> None:
    # 1. Create a canonical Exercise in the database
    canonical_ex = Exercise(
        title="Exercice Canonique Pré-existant",
        instructions="Consignes d'exercice",
        prompt="Énoncé pérenne dans la bibliothèque",
        domain="reading",
        category="reading",
        level="B2",
        difficulty="medium",
        question_type="single_choice",
        response_type="single_choice",
        points=1,
        options_payload=[{"content": "A", "is_correct": True}],
        status="draft",
        is_published=False,
        created_by_user_id=admin_user.id,
    )
    db_session.add(canonical_ex)
    await db_session.commit()
    await db_session.refresh(canonical_ex)

    # 2. Create a staging row that references this exercise
    job, rows = await _create_job_with_rows(
        db_session, admin_user.id, "lot_committed.json", 1
    )
    staged_row = rows[0]
    staged_row.created_exercise_id = canonical_ex.id
    staged_row.commit_status = "committed"
    job.committed_rows = 1
    await db_session.commit()

    # 3. Delete the staged row
    resp = await client.delete(
        f"/api/v1/admin/content/exercises/import/rows/{staged_row.id}",
        headers=admin_headers,
    )
    assert resp.status_code == 200

    # 4. Verify canonical exercise in `exercises` table is COMPLETELY UNTOUCHED
    ex_stmt = select(Exercise).where(Exercise.id == canonical_ex.id)
    existing_ex = (await db_session.execute(ex_stmt)).scalar_one_or_none()
    assert existing_ex is not None
    assert existing_ex.title == "Exercice Canonique Pré-existant"
    assert existing_ex.id == canonical_ex.id


@pytest.mark.asyncio
async def test_delete_non_existent_row_and_job_404(
    client: AsyncClient,
    admin_headers: dict[str, str],
) -> None:
    random_id = uuid.uuid4()
    resp_row = await client.delete(
        f"/api/v1/admin/content/exercises/import/rows/{random_id}",
        headers=admin_headers,
    )
    assert resp_row.status_code == 404

    resp_job = await client.delete(
        f"/api/v1/admin/content/exercises/import/jobs/{random_id}",
        headers=admin_headers,
    )
    assert resp_job.status_code == 404


@pytest.mark.asyncio
async def test_delete_unauthorized_rbac(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    student_headers: dict[str, str],
) -> None:
    job, rows = await _create_job_with_rows(
        db_session, admin_user.id, "rbac_test.json", 1
    )

    resp = await client.delete(
        f"/api/v1/admin/content/exercises/import/rows/{rows[0].id}",
        headers=student_headers,
    )
    assert resp.status_code == 403

    resp_batch = await client.post(
        "/api/v1/admin/content/exercises/import/rows/batch-delete",
        headers=student_headers,
        json={"row_ids": [str(rows[0].id)]},
    )
    assert resp_batch.status_code == 403

    resp_job = await client.delete(
        f"/api/v1/admin/content/exercises/import/jobs/{job.id}",
        headers=student_headers,
    )
    assert resp_job.status_code == 403
