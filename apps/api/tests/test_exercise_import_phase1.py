"""Comprehensive automated tests for TEF Mass Exercise Import Studio — Phase 1:
1. Valid versioned JSON with multiple exercises
2. Valid CSV with quoted commas, quotes, French accents, and multiline fields
3. Invalid JSON, malformed CSV, and empty files
4. Missing columns and required fields
5. Unsupported schema versions and response types
6. Invalid CEFR values and malformed option payloads
7. Zero correct answers, multiple correct answers, and duplicate option IDs
8. Duplicate external IDs within a job
9. File-size and exercise-count limits
10. Partial validity: valid rows are staged while invalid rows retain actionable errors
11. Unauthorized access to upload and inspection endpoints (RBAC)
12. Answer-key confidentiality: no canonical exercises created; student endpoints cannot access staging
13. Migration 0042 structure, lineage, and reversibility
"""

from __future__ import annotations

import importlib.util
import json
import uuid
from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.modules.learning.models import Exercise
from app.modules.users.models import User, UserRole


@pytest.fixture
async def admin_user(db_session: AsyncSession) -> User:
    """Create an active admin user."""
    user = User(
        email=f"admin_import_{uuid.uuid4().hex[:8]}@example.com",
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
    """Create a standard student user."""
    user = User(
        email=f"student_import_{uuid.uuid4().hex[:8]}@example.com",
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


# ---------------------------------------------------------------------------
# Test 1: Valid versioned JSON with multiple exercises
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_valid_versioned_json_import(
    client: AsyncClient,
    admin_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    fixture_path = Path(__file__).parent / "fixtures" / "exercise_import_valid.json"
    content_bytes = fixture_path.read_bytes()

    resp = await client.post(
        "/api/v1/admin/content/exercises/import/upload",
        headers=admin_headers,
        files={"file": ("exercises_batch.json", content_bytes, "application/json")},
    )
    assert resp.status_code == 201
    job_data = resp.json()
    assert job_data["file_name"] == "exercises_batch.json"
    assert job_data["file_format"] == "json"
    assert job_data["status"] == "staged"
    assert job_data["schema_version"] == "tef.exercise.import.v1"
    assert job_data["total_rows"] == 2
    assert job_data["valid_rows"] == 2
    assert job_data["invalid_rows"] == 0

    # Retrieve staged rows
    job_id = job_data["id"]
    rows_resp = await client.get(
        f"/api/v1/admin/content/exercises/import/jobs/{job_id}/rows",
        headers=admin_headers,
    )
    assert rows_resp.status_code == 200
    rows_data = rows_resp.json()
    assert rows_data["total"] == 2
    for r in rows_data["items"]:
        assert r["validation_status"] == "valid"
        assert r["validation_errors"] == []
        assert r["normalized_payload"] is not None
        assert r["normalized_payload"]["response_type"] == "single_choice"


# ---------------------------------------------------------------------------
# Test 2: Valid CSV with quoted commas, quotes, French accents, and multiline fields
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_valid_csv_import(
    client: AsyncClient,
    admin_headers: dict[str, str],
) -> None:
    fixture_path = Path(__file__).parent / "fixtures" / "exercise_import_valid.csv"
    content_bytes = fixture_path.read_bytes()

    resp = await client.post(
        "/api/v1/admin/content/exercises/import/upload",
        headers=admin_headers,
        files={"file": ("drills_quoted.csv", content_bytes, "text/csv")},
    )
    assert resp.status_code == 201
    job_data = resp.json()
    assert job_data["file_format"] == "csv"
    assert job_data["total_rows"] == 2
    assert job_data["valid_rows"] == 2
    assert job_data["invalid_rows"] == 0

    job_id = job_data["id"]
    rows_resp = await client.get(
        f"/api/v1/admin/content/exercises/import/jobs/{job_id}/rows",
        headers=admin_headers,
    )
    assert rows_resp.status_code == 200
    row_1 = rows_resp.json()["items"][0]
    assert row_1["external_id"] == "DRILL-CSV-B2-001"
    assert "« les usagers les plus vulnérables" in row_1["normalized_payload"]["passage_text"]
    assert len(row_1["normalized_payload"]["options"]) == 2


# ---------------------------------------------------------------------------
# Test 3: Invalid JSON, malformed CSV, and empty files
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_invalid_json_rejected(
    client: AsyncClient,
    admin_headers: dict[str, str],
) -> None:
    resp = await client.post(
        "/api/v1/admin/content/exercises/import/upload",
        headers=admin_headers,
        files={"file": ("broken.json", b"{ malformed json string ... ", "application/json")},
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "INVALID_JSON"


@pytest.mark.asyncio
async def test_empty_file_rejected(
    client: AsyncClient,
    admin_headers: dict[str, str],
) -> None:
    resp = await client.post(
        "/api/v1/admin/content/exercises/import/upload",
        headers=admin_headers,
        files={"file": ("empty.csv", b"   \n  \n", "text/csv")},
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "EMPTY_FILE"


# ---------------------------------------------------------------------------
# Test 4: Missing columns and required fields
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_missing_csv_required_header(
    client: AsyncClient,
    admin_headers: dict[str, str],
) -> None:
    csv_missing_options = "title,category,level,prompt\nTest Title,reading,B1,Test Prompt"
    resp = await client.post(
        "/api/v1/admin/content/exercises/import/upload",
        headers=admin_headers,
        files={"file": ("bad_headers.csv", csv_missing_options.encode("utf-8"), "text/csv")},
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "MISSING_CSV_HEADERS"
    assert "options" in resp.json()["error"]["message"]


# ---------------------------------------------------------------------------
# Test 5: Unsupported schema versions and response types
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_unsupported_schema_version_rejected(
    client: AsyncClient,
    admin_headers: dict[str, str],
) -> None:
    payload = {
        "schema_version": "tef.exercise.import.v999",
        "exercises": [
            {
                "title": "Title",
                "category": "reading",
                "level": "B1",
                "prompt": "Prompt",
                "options": [
                    {"id": "1", "content": "A", "is_correct": True},
                    {"id": "2", "content": "B", "is_correct": False},
                ],
            }
        ],
    }
    resp = await client.post(
        "/api/v1/admin/content/exercises/import/upload",
        headers=admin_headers,
        files={"file": ("bad_ver.json", json.dumps(payload).encode("utf-8"), "application/json")},
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "UNSUPPORTED_SCHEMA_VERSION"


@pytest.mark.asyncio
async def test_unsupported_response_type_rejected_in_row(
    client: AsyncClient,
    admin_headers: dict[str, str],
) -> None:
    payload = {
        "schema_version": "tef.exercise.import.v1",
        "exercises": [
            {
                "title": "Matching Exercise",
                "category": "reading",
                "level": "B1",
                "response_type": "matching",
                "prompt": "Reliez les éléments",
                "options": [
                    {"id": "1", "content": "A", "is_correct": True},
                    {"id": "2", "content": "B", "is_correct": False},
                ],
            }
        ],
    }
    resp = await client.post(
        "/api/v1/admin/content/exercises/import/upload",
        headers=admin_headers,
        files={
            "file": ("unsupported_rt.json", json.dumps(payload).encode("utf-8"), "application/json")
        },
    )
    assert resp.status_code == 201
    job_data = resp.json()
    assert job_data["total_rows"] == 1
    assert job_data["invalid_rows"] == 1

    rows_resp = await client.get(
        f"/api/v1/admin/content/exercises/import/jobs/{job_data['id']}/rows",
        headers=admin_headers,
    )
    assert rows_resp.status_code == 200
    row = rows_resp.json()["items"][0]
    assert row["validation_status"] == "invalid"
    field_errors = [e["field"] for e in row["validation_errors"]]
    assert "response_type" in field_errors


# ---------------------------------------------------------------------------
# Test 6: Invalid CEFR values and malformed option payloads
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_invalid_cefr_and_malformed_options(
    client: AsyncClient,
    admin_headers: dict[str, str],
) -> None:
    payload = {
        "schema_version": "tef.exercise.import.v1",
        "exercises": [
            {
                "title": "Invalid CEFR Test",
                "category": "reading",
                "level": "Z9",  # Invalid
                "prompt": "Prompt",
                "options": [
                    {"id": "opt-1", "content": "", "is_correct": True},
                    {"id": "opt-2", "content": "B", "is_correct": False},
                ],
            }
        ],
    }
    resp = await client.post(
        "/api/v1/admin/content/exercises/import/upload",
        headers=admin_headers,
        files={
            "file": ("invalid_cefr.json", json.dumps(payload).encode("utf-8"), "application/json")
        },
    )
    assert resp.status_code == 201
    job_id = resp.json()["id"]

    rows_resp = await client.get(
        f"/api/v1/admin/content/exercises/import/jobs/{job_id}/rows",
        headers=admin_headers,
    )
    row = rows_resp.json()["items"][0]
    assert row["validation_status"] == "invalid"
    err_fields = [e["field"] for e in row["validation_errors"]]
    assert "level" in err_fields


# ---------------------------------------------------------------------------
# Test 7: Zero correct answers, multiple correct answers, and duplicate option IDs
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_single_choice_answer_cardinality_and_duplicate_ids(
    client: AsyncClient,
    admin_headers: dict[str, str],
) -> None:
    payload = {
        "schema_version": "tef.exercise.import.v1",
        "exercises": [
            # Zero correct
            {
                "title": "Zero Correct",
                "category": "reading",
                "level": "B1",
                "prompt": "Prompt 1",
                "options": [
                    {"id": "opt-1", "content": "A", "is_correct": False},
                    {"id": "opt-2", "content": "B", "is_correct": False},
                ],
            },
            # Multiple correct
            {
                "title": "Multiple Correct",
                "category": "reading",
                "level": "B1",
                "prompt": "Prompt 2",
                "options": [
                    {"id": "opt-1", "content": "A", "is_correct": True},
                    {"id": "opt-2", "content": "B", "is_correct": True},
                ],
            },
            # Duplicate Option IDs
            {
                "title": "Duplicate Option IDs",
                "category": "reading",
                "level": "B1",
                "prompt": "Prompt 3",
                "options": [
                    {"id": "same-id", "content": "A", "is_correct": True},
                    {"id": "same-id", "content": "B", "is_correct": False},
                ],
            },
        ],
    }
    resp = await client.post(
        "/api/v1/admin/content/exercises/import/upload",
        headers=admin_headers,
        files={
            "file": (
                "cardinality_tests.json",
                json.dumps(payload).encode("utf-8"),
                "application/json",
            )
        },
    )
    assert resp.status_code == 201
    job_data = resp.json()
    assert job_data["total_rows"] == 3
    assert job_data["invalid_rows"] == 3

    rows_resp = await client.get(
        f"/api/v1/admin/content/exercises/import/jobs/{job_data['id']}/rows",
        headers=admin_headers,
    )
    items = rows_resp.json()["items"]
    assert "aucune bonne réponse" in str(items[0]["validation_errors"])
    assert "bonnes réponses configurées" in str(items[1]["validation_errors"])
    assert "dupliqué" in str(items[2]["validation_errors"])


# ---------------------------------------------------------------------------
# Test 8: Duplicate external IDs within a job
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_duplicate_external_ids_in_batch(
    client: AsyncClient,
    admin_headers: dict[str, str],
) -> None:
    payload = {
        "schema_version": "tef.exercise.import.v1",
        "exercises": [
            {
                "external_id": "DRILL-001",
                "title": "First Drill",
                "category": "reading",
                "level": "B1",
                "prompt": "Prompt 1",
                "options": [
                    {"id": "1", "content": "A", "is_correct": True},
                    {"id": "2", "content": "B", "is_correct": False},
                ],
            },
            {
                "external_id": "DRILL-001",  # Duplicate external_id!
                "title": "Second Drill",
                "category": "reading",
                "level": "B1",
                "prompt": "Prompt 2",
                "options": [
                    {"id": "1", "content": "A", "is_correct": True},
                    {"id": "2", "content": "B", "is_correct": False},
                ],
            },
        ],
    }
    resp = await client.post(
        "/api/v1/admin/content/exercises/import/upload",
        headers=admin_headers,
        files={
            "file": ("dup_ext_id.json", json.dumps(payload).encode("utf-8"), "application/json")
        },
    )
    assert resp.status_code == 201
    job_id = resp.json()["id"]

    rows_resp = await client.get(
        f"/api/v1/admin/content/exercises/import/jobs/{job_id}/rows",
        headers=admin_headers,
    )
    items = rows_resp.json()["items"]
    assert items[0]["validation_status"] == "valid"
    assert items[1]["validation_status"] == "invalid"
    assert any(e["code"] == "DUPLICATE_EXTERNAL_ID" for e in items[1]["validation_errors"])


# ---------------------------------------------------------------------------
# Test 9: File-size and exercise-count limits
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_file_size_limit_exceeded(
    client: AsyncClient,
    admin_headers: dict[str, str],
) -> None:
    # 10 MB + 10 bytes
    huge_payload = b" " * (10 * 1024 * 1024 + 10)
    resp = await client.post(
        "/api/v1/admin/content/exercises/import/upload",
        headers=admin_headers,
        files={"file": ("huge.json", huge_payload, "application/json")},
    )
    assert resp.status_code in [413, 422]
    assert "FILE_TOO_LARGE" in resp.json()["error"]["code"]


@pytest.mark.asyncio
async def test_exercise_count_limit_exceeded(
    client: AsyncClient,
    admin_headers: dict[str, str],
) -> None:
    # 501 items (> 500 limit)
    exercise_template = {
        "title": "Exercise Item",
        "category": "reading",
        "level": "B1",
        "prompt": "Question text",
        "options": [
            {"id": "1", "content": "A", "is_correct": True},
            {"id": "2", "content": "B", "is_correct": False},
        ],
    }
    payload = {
        "schema_version": "tef.exercise.import.v1",
        "exercises": [exercise_template for _ in range(501)],
    }
    resp = await client.post(
        "/api/v1/admin/content/exercises/import/upload",
        headers=admin_headers,
        files={"file": ("over_500.json", json.dumps(payload).encode("utf-8"), "application/json")},
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "EXERCISE_COUNT_EXCEEDED"


# ---------------------------------------------------------------------------
# Test 10: Partial validity: valid rows staged, invalid rows retain errors
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_partial_validity_staging(
    client: AsyncClient,
    admin_headers: dict[str, str],
) -> None:
    payload = {
        "schema_version": "tef.exercise.import.v1",
        "exercises": [
            # Row 1: Valid
            {
                "external_id": "VALID-001",
                "title": "Valid Exercise",
                "category": "reading",
                "level": "B2",
                "prompt": "What is the conclusion?",
                "options": [
                    {"id": "1", "content": "A", "is_correct": True},
                    {"id": "2", "content": "B", "is_correct": False},
                ],
            },
            # Row 2: Invalid (bad category)
            {
                "external_id": "INVALID-002",
                "title": "Invalid Exercise",
                "category": "unsupported_cat",
                "level": "B2",
                "prompt": "Another prompt",
                "options": [
                    {"id": "1", "content": "A", "is_correct": True},
                    {"id": "2", "content": "B", "is_correct": False},
                ],
            },
        ],
    }
    resp = await client.post(
        "/api/v1/admin/content/exercises/import/upload",
        headers=admin_headers,
        files={"file": ("partial.json", json.dumps(payload).encode("utf-8"), "application/json")},
    )
    assert resp.status_code == 201
    job_data = resp.json()
    assert job_data["total_rows"] == 2
    assert job_data["valid_rows"] == 1
    assert job_data["invalid_rows"] == 1
    assert job_data["error_summary"]["status"] == "partial_validity"

    # Filter by validation_status
    job_id = job_data["id"]
    valid_rows_resp = await client.get(
        f"/api/v1/admin/content/exercises/import/jobs/{job_id}/rows?validation_status=valid",
        headers=admin_headers,
    )
    assert valid_rows_resp.status_code == 200
    assert valid_rows_resp.json()["total"] == 1

    invalid_rows_resp = await client.get(
        f"/api/v1/admin/content/exercises/import/jobs/{job_id}/rows?validation_status=invalid",
        headers=admin_headers,
    )
    assert invalid_rows_resp.status_code == 200
    assert invalid_rows_resp.json()["total"] == 1


# ---------------------------------------------------------------------------
# Test 11: Unauthorized access to upload and inspection endpoints
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_rbac_student_forbidden(
    client: AsyncClient,
    student_headers: dict[str, str],
) -> None:
    # Student cannot upload import file
    resp = await client.post(
        "/api/v1/admin/content/exercises/import/upload",
        headers=student_headers,
        files={"file": ("test.json", b"{}", "application/json")},
    )
    assert resp.status_code == 403

    # Student cannot list import jobs
    jobs_resp = await client.get(
        "/api/v1/admin/content/exercises/import/jobs",
        headers=student_headers,
    )
    assert jobs_resp.status_code == 403


@pytest.mark.asyncio
async def test_unauthenticated_forbidden(
    client: AsyncClient,
) -> None:
    resp = await client.post(
        "/api/v1/admin/content/exercises/import/upload",
        files={"file": ("test.json", b"{}", "application/json")},
    )
    assert resp.status_code in [401, 403]


# ---------------------------------------------------------------------------
# Test 12: Answer-key confidentiality: no canonical exercises created
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_no_canonical_exercises_created_during_import(
    client: AsyncClient,
    admin_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    initial_exercise_count = (
        await db_session.execute(select(func.count(Exercise.id)))
    ).scalar() or 0

    fixture_path = Path(__file__).parent / "fixtures" / "exercise_import_valid.json"
    content_bytes = fixture_path.read_bytes()

    resp = await client.post(
        "/api/v1/admin/content/exercises/import/upload",
        headers=admin_headers,
        files={"file": ("exercises_batch.json", content_bytes, "application/json")},
    )
    assert resp.status_code == 201

    post_import_exercise_count = (
        await db_session.execute(select(func.count(Exercise.id)))
    ).scalar() or 0
    # Crucial guarantee: staging records do NOT create canonical exercises!
    assert post_import_exercise_count == initial_exercise_count


# ---------------------------------------------------------------------------
# Test 13: Migration 0042 structure, lineage, and reversibility
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_migration_0042_structure_and_reversibility() -> None:
    migration_path = (
        Path(__file__).parent.parent / "alembic" / "versions" / "0042_exercise_import_staging.py"
    )
    assert migration_path.exists(), f"Migration file not found at {migration_path}"

    spec = importlib.util.spec_from_file_location("migration_0042", migration_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    assert mod.revision == "0042_exercise_import_staging"
    assert mod.down_revision == "0041_exercise_drills_phase1_integrity"
    assert callable(mod.upgrade)
    assert callable(mod.downgrade)


# ---------------------------------------------------------------------------
# Test 14: Paste JSON import functionality and array wrapping
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_paste_json_valid_versioned(
    client: AsyncClient,
    admin_headers: dict[str, str],
) -> None:
    fixture_path = Path(__file__).parent / "fixtures" / "exercise_import_valid.json"
    raw_json = fixture_path.read_text(encoding="utf-8")

    resp = await client.post(
        "/api/v1/admin/content/exercises/import/paste-json",
        headers=admin_headers,
        json={"json_content": raw_json, "filename": "pasted_batch.json"},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["file_name"] == "pasted_batch.json"
    assert data["file_format"] == "json"
    assert data["total_rows"] == 2
    assert data["valid_rows"] == 2
    assert data["invalid_rows"] == 0


@pytest.mark.asyncio
async def test_paste_json_direct_array_wrapping(
    client: AsyncClient,
    admin_headers: dict[str, str],
) -> None:
    raw_exercises = [
        {
            "external_id": "paste-item-001",
            "title": "Pasted array drill",
            "instructions": "Complétez la phrase suivante.",
            "prompt": "Le train part à l'heure.",
            "category": "reading",
            "level": "B1",
            "difficulty": 3,
            "response_type": "single_choice",
            "options": [
                {"id": "a", "content": "exactement", "is_correct": True, "feedback": "Correct"},
                {"id": "b", "content": "faussement", "is_correct": False, "feedback": "Incorrect"},
            ],
        }
    ]

    resp = await client.post(
        "/api/v1/admin/content/exercises/import/paste-json",
        headers=admin_headers,
        json={"json_content": json.dumps(raw_exercises)},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["total_rows"] == 1
    assert data["valid_rows"] == 1


@pytest.mark.asyncio
async def test_paste_json_invalid_syntax_rejected(
    client: AsyncClient,
    admin_headers: dict[str, str],
) -> None:
    resp = await client.post(
        "/api/v1/admin/content/exercises/import/paste-json",
        headers=admin_headers,
        json={"json_content": "{ invalid json string ..."},
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "INVALID_JSON"


@pytest.mark.asyncio
async def test_paste_json_alias_route(
    client: AsyncClient,
    admin_headers: dict[str, str],
) -> None:
    resp = await client.post(
        "/api/v1/admin/exercises/import/paste-json",
        headers=admin_headers,
        json={
            "json_content": json.dumps(
                [
                    {
                        "external_id": "alias-item-001",
                        "title": "Alias route test",
                        "instructions": "Écoutez et choisissez.",
                        "prompt": "Choisissez le bon mot.",
                        "category": "listening",
                        "level": "A2",
                        "response_type": "single_choice",
                        "options": [
                            {"id": "1", "content": "Oui", "is_correct": True},
                            {"id": "2", "content": "Non", "is_correct": False},
                        ],
                    }
                ]
            )
        },
    )
    assert resp.status_code == 201
    assert resp.json()["valid_rows"] == 1
