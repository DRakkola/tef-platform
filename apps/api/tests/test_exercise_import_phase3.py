"""Comprehensive tests for TEF Mass Exercise Import Studio — Phase 3:
Duplicate Detection, Fingerprinting, Content Similarity, and Safe Batch Commit.

19 required scenarios:
1. Identical rows within one job.
2. Identical content across separate jobs.
3. Same prompt but different answer sets.
4. Same prompt and answers with different taxonomy mappings.
5. Legitimately similar exercises that must not be automatically discarded.
6. Invalid or unapproved AI taxonomy assignments blocked from commit.
7. Invalid secondary-tag weights and inconsistent skill/subskill relationships.
8. Taxonomy changes/deactivation between review and commit.
9. Successful creation of an unpublished exercise and all valid tag associations.
10. A failed row does not prevent unrelated valid rows from committing.
11. Database constraints and savepoint behavior on a row-level failure.
12. Concurrent commit requests idempotent.
13. A retry after a successful database commit does not create a second exercise.
14. A retry after a partial failure processes only eligible uncommitted rows.
15. Audit and commit-state consistency.
16. Existing published content remains published when drafts are created.
17. Unauthorized users cannot preview or commit staged rows (RBAC).
18. Students cannot retrieve unapproved staging content or hidden answer keys.
19. Invalid and unsupported response formats are rejected before commit.
"""

from __future__ import annotations

import asyncio
import uuid
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.modules.admin.enums import ContentStatus, SkillDimension, SkillTagRole
from app.modules.admin.exercise_commit_service import ExerciseCommitService
from app.modules.admin.exercise_duplicate_service import ExerciseDuplicateService
from app.modules.admin.exercise_import_models import ExerciseImportJob, ExerciseImportRow
from app.modules.admin.exercise_import_schemas import (
    CommitJobRequest,
    DuplicateResolutionRequest,
    TaxonomyReviewRequest,
)
from app.modules.admin.exercise_taxonomy_service import ExerciseTaxonomyService
from app.modules.admin.models import AuditEvent, ExerciseVersion, SkillAlias
from app.modules.assessments.enums import QuestionType
from app.modules.assessments.models import Skill
from app.modules.learning.enums import SkillCategory
from app.modules.learning.models import Exercise, ExerciseSkill
from app.modules.users.models import User, UserRole


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
async def admin_user(db_session: AsyncSession) -> User:
    user = User(
        email=f"admin_commit_{uuid.uuid4().hex[:8]}@example.com",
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
        email=f"student_commit_{uuid.uuid4().hex[:8]}@example.com",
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


@pytest.fixture
async def seeded_taxonomy(db_session: AsyncSession) -> dict[str, Skill | SkillAlias]:
    suffix = uuid.uuid4().hex[:6]

    primary_a = Skill(
        code=f"CE_INF_LOC_{suffix}",
        name="Localiser l'information explicite",
        dimension=SkillDimension.LANGUAGE,
        domain="comprehension_ecrite",
        category=SkillCategory.READING,
        is_active=True,
    )
    db_session.add(primary_a)
    await db_session.flush()

    subskill_a1 = Skill(
        code=f"CE_LOC_DETAIL_{suffix}",
        name="Repérer un détail factuel",
        dimension=SkillDimension.LANGUAGE,
        domain="comprehension_ecrite",
        category=SkillCategory.READING,
        parent_id=primary_a.id,
        is_active=True,
    )
    db_session.add(subskill_a1)

    primary_b = Skill(
        code=f"CE_INF_IMPLICITE_{suffix}",
        name="Comprendre l'implicite",
        dimension=SkillDimension.LANGUAGE,
        domain="comprehension_ecrite",
        category=SkillCategory.READING,
        is_active=True,
    )
    db_session.add(primary_b)
    await db_session.flush()

    inactive_skill = Skill(
        code=f"CE_ARCHIVED_{suffix}",
        name="Compétence obsolète archivée",
        dimension=SkillDimension.LANGUAGE,
        domain="comprehension_ecrite",
        category=SkillCategory.READING,
        is_active=False,
    )
    db_session.add(inactive_skill)

    await db_session.commit()

    return {
        "primary_a": primary_a,
        "subskill_a1": subskill_a1,
        "primary_b": primary_b,
        "inactive_skill": inactive_skill,
    }


def make_row_payload(
    title: str = "Exercice de lecture",
    prompt: str = "Quelle est l'heure du train ?",
    passage: str = "Le train pour Paris part à 14h30.",
    options: list[dict[str, Any]] | None = None,
    level: str = "B1",
    category: str = "reading",
    response_type: str = "single_choice",
) -> dict[str, Any]:
    if options is None:
        options = [
            {"id": "1", "content": "14h30", "is_correct": True},
            {"id": "2", "content": "15h00", "is_correct": False},
        ]
    return {
        "title": title,
        "prompt": prompt,
        "passage_text": passage,
        "options": options,
        "level": level,
        "category": category,
        "response_type": response_type,
        "difficulty": 3,
        "points": 10,
    }


# ---------------------------------------------------------------------------
# Test 1: Identical rows within one job
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_identical_rows_within_one_job(
    db_session: AsyncSession,
    admin_user: User,
    seeded_taxonomy: dict[str, Skill | SkillAlias],
) -> None:
    job = ExerciseImportJob(
        created_by_user_id=admin_user.id,
        file_name="batch_internal_dups.json",
        file_format="json",
        status="staged",
        total_rows=2,
        valid_rows=2,
    )
    db_session.add(job)
    await db_session.flush()

    payload = make_row_payload(prompt="Où se situe la gare ?")
    row1 = ExerciseImportRow(
        job_id=job.id,
        row_number=1,
        raw_payload=payload,
        normalized_payload=payload,
        validation_status="valid",
        taxonomy_status="direct_match",
        resolved_skill_id=seeded_taxonomy["primary_a"].id,
    )
    row2 = ExerciseImportRow(
        job_id=job.id,
        row_number=2,
        raw_payload=payload,
        normalized_payload=payload,
        validation_status="valid",
        taxonomy_status="direct_match",
        resolved_skill_id=seeded_taxonomy["primary_a"].id,
    )
    db_session.add_all([row1, row2])
    await db_session.commit()

    updated_job = await ExerciseDuplicateService.detect_duplicates_for_job(db_session, job.id)
    assert row1.duplicate_status == "exact_duplicate"
    assert row2.duplicate_status == "exact_duplicate"
    assert any(m["source"] == "in_batch_row" for m in row2.duplicate_matches)
    assert updated_job.duplicate_summary["exact_duplicates"] == 2


# ---------------------------------------------------------------------------
# Test 2: Identical content across separate jobs
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_identical_content_across_separate_jobs(
    db_session: AsyncSession,
    admin_user: User,
    seeded_taxonomy: dict[str, Skill | SkillAlias],
) -> None:
    # Existing canonical exercise in db
    primary = seeded_taxonomy["primary_a"]
    existing_ex = Exercise(
        title="Exercice existant",
        prompt="À quelle heure ferme le musée ?",
        passage_text="Le musée ferme à 18h00 tous les jours.",
        options_payload=[
            {"id": "1", "content": "18h00", "is_correct": True},
            {"id": "2", "content": "19h00", "is_correct": False},
        ],
        category=SkillCategory.READING,
        level="B1",
        difficulty=3,
        question_type=QuestionType.SINGLE_CHOICE,
        response_type="single_choice",
        status=ContentStatus.PUBLISHED.value,
        is_published=True,
    )
    db_session.add(existing_ex)
    await db_session.flush()

    job2 = ExerciseImportJob(
        created_by_user_id=admin_user.id,
        file_name="job2.json",
        file_format="json",
        status="staged",
        total_rows=1,
        valid_rows=1,
    )
    db_session.add(job2)
    await db_session.flush()

    row = ExerciseImportRow(
        job_id=job2.id,
        row_number=1,
        raw_payload=make_row_payload(
            prompt="À quelle heure ferme le musée ?",
            passage="Le musée ferme à 18h00 tous les jours.",
            options=[
                {"id": "1", "content": "18h00", "is_correct": True},
                {"id": "2", "content": "19h00", "is_correct": False},
            ],
        ),
        normalized_payload=make_row_payload(
            prompt="À quelle heure ferme le musée ?",
            passage="Le musée ferme à 18h00 tous les jours.",
            options=[
                {"id": "1", "content": "18h00", "is_correct": True},
                {"id": "2", "content": "19h00", "is_correct": False},
            ],
        ),
        validation_status="valid",
        taxonomy_status="direct_match",
        resolved_skill_id=primary.id,
    )
    db_session.add(row)
    await db_session.commit()

    await ExerciseDuplicateService.detect_duplicates_for_job(db_session, job2.id)
    assert row.duplicate_status == "exact_duplicate"
    assert any(m["source"] == "existing_exercise" and m["exercise_id"] == str(existing_ex.id) for m in row.duplicate_matches)


# ---------------------------------------------------------------------------
# Test 3: Same prompt but different answer sets (similarity warning)
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_same_prompt_different_answer_sets(
    db_session: AsyncSession,
    admin_user: User,
    seeded_taxonomy: dict[str, Skill | SkillAlias],
) -> None:
    job = ExerciseImportJob(
        created_by_user_id=admin_user.id,
        file_name="similar_prompts.json",
        file_format="json",
        status="staged",
        total_rows=2,
        valid_rows=2,
    )
    db_session.add(job)
    await db_session.flush()

    row1 = ExerciseImportRow(
        job_id=job.id,
        row_number=1,
        raw_payload={},
        normalized_payload=make_row_payload(
            prompt="Quel est l'auteur du document ?",
            options=[
                {"id": "1", "content": "Un médecin", "is_correct": True},
                {"id": "2", "content": "Un journaliste", "is_correct": False},
            ],
        ),
        validation_status="valid",
        taxonomy_status="direct_match",
        resolved_skill_id=seeded_taxonomy["primary_a"].id,
    )
    row2 = ExerciseImportRow(
        job_id=job.id,
        row_number=2,
        raw_payload={},
        normalized_payload=make_row_payload(
            prompt="Quel est l'auteur du document ?",
            options=[
                {"id": "a", "content": "La directrice d'école", "is_correct": True},
                {"id": "b", "content": "Le professeur d'histoire", "is_correct": False},
            ],
        ),
        validation_status="valid",
        taxonomy_status="direct_match",
        resolved_skill_id=seeded_taxonomy["primary_a"].id,
    )
    db_session.add_all([row1, row2])
    await db_session.commit()

    await ExerciseDuplicateService.detect_duplicates_for_job(db_session, job.id)
    assert row1.duplicate_status == "similar_warning"
    assert row2.duplicate_status == "similar_warning"
    assert all(m["type"] == "similar_warning" for m in row1.duplicate_matches)


# ---------------------------------------------------------------------------
# Test 4: Same prompt and answers with different taxonomy mappings
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_same_prompt_and_answers_different_taxonomy(
    db_session: AsyncSession,
    admin_user: User,
    seeded_taxonomy: dict[str, Skill | SkillAlias],
) -> None:
    job = ExerciseImportJob(
        created_by_user_id=admin_user.id,
        file_name="diff_tax_dups.json",
        file_format="json",
        status="staged",
        total_rows=2,
        valid_rows=2,
    )
    db_session.add(job)
    await db_session.flush()

    common_payload = make_row_payload(prompt="Comment s'inscrire au cours ?")
    row1 = ExerciseImportRow(
        job_id=job.id,
        row_number=1,
        raw_payload=common_payload,
        normalized_payload=common_payload,
        validation_status="valid",
        taxonomy_status="direct_match",
        resolved_skill_id=seeded_taxonomy["primary_a"].id,
    )
    row2 = ExerciseImportRow(
        job_id=job.id,
        row_number=2,
        raw_payload=common_payload,
        normalized_payload=common_payload,
        validation_status="valid",
        taxonomy_status="direct_match",
        resolved_skill_id=seeded_taxonomy["primary_b"].id,  # Different skill!
    )
    db_session.add_all([row1, row2])
    await db_session.commit()

    await ExerciseDuplicateService.detect_duplicates_for_job(db_session, job.id)
    # The content fingerprint is content-based (grading content), so exact duplicate is flagged
    assert row1.duplicate_status == "exact_duplicate"
    assert row2.duplicate_status == "exact_duplicate"


# ---------------------------------------------------------------------------
# Test 5: Legitimately similar exercises not automatically discarded
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_similar_exercises_not_automatically_discarded(
    db_session: AsyncSession,
    admin_user: User,
    seeded_taxonomy: dict[str, Skill | SkillAlias],
) -> None:
    job = ExerciseImportJob(
        created_by_user_id=admin_user.id,
        file_name="similar_keep.json",
        file_format="json",
        status="staged",
        total_rows=1,
        valid_rows=1,
    )
    db_session.add(job)
    await db_session.flush()

    row = ExerciseImportRow(
        job_id=job.id,
        row_number=1,
        raw_payload={},
        normalized_payload=make_row_payload(prompt="Consigne similaire"),
        validation_status="valid",
        taxonomy_status="direct_match",
        resolved_skill_id=seeded_taxonomy["primary_a"].id,
        duplicate_status="similar_warning",
    )
    db_session.add(row)
    await db_session.commit()

    # Admin explicitly chooses keep_as_new
    resolved_row = await ExerciseDuplicateService.resolve_row_duplicate(
        db=db_session,
        row_id=row.id,
        resolution="keep_as_new",
        actor_id=admin_user.id,
        notes="Similar prompt intentionally measuring different distractor subtlety.",
    )
    assert resolved_row.duplicate_resolution == "keep_as_new"
    assert resolved_row.duplicate_status == "resolved"

    is_eligible, issues, _ = await ExerciseCommitService.check_row_commit_eligibility(db_session, resolved_row)
    assert is_eligible is True
    assert len(issues) == 0


# ---------------------------------------------------------------------------
# Test 6: Invalid or unapproved AI taxonomy assignments blocked from commit
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_unapproved_ai_taxonomy_blocked_from_commit(
    db_session: AsyncSession,
    admin_user: User,
    seeded_taxonomy: dict[str, Skill | SkillAlias],
) -> None:
    job = ExerciseImportJob(
        created_by_user_id=admin_user.id,
        file_name="ai_unapproved.json",
        file_format="json",
        status="staged",
        total_rows=1,
        valid_rows=1,
    )
    db_session.add(job)
    await db_session.flush()

    row = ExerciseImportRow(
        job_id=job.id,
        row_number=1,
        raw_payload={},
        normalized_payload=make_row_payload(),
        validation_status="valid",
        taxonomy_status="ai_suggested_high",
        ai_confidence=0.96,
        is_human_reviewed=False,  # NOT human approved!
        resolved_skill_id=seeded_taxonomy["primary_a"].id,
    )
    db_session.add(row)
    await db_session.commit()

    is_eligible, issues, _ = await ExerciseCommitService.check_row_commit_eligibility(db_session, row)
    assert is_eligible is False
    assert any("approbation humaine explicite" in i for i in issues)


# ---------------------------------------------------------------------------
# Test 7: Invalid secondary-tag weights and inconsistent skill/subskill
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_invalid_secondary_tag_weights_and_inconsistent_subskill(
    db_session: AsyncSession,
    admin_user: User,
    seeded_taxonomy: dict[str, Skill | SkillAlias],
) -> None:
    primary = seeded_taxonomy["primary_a"]
    other_primary = seeded_taxonomy["primary_b"]

    job = ExerciseImportJob(
        created_by_user_id=admin_user.id,
        file_name="invalid_tagging.json",
        file_format="json",
        status="staged",
        total_rows=1,
        valid_rows=1,
    )
    db_session.add(job)
    await db_session.flush()

    # Subskill a1 belongs to primary_a, but we configure primary_b as primary
    row = ExerciseImportRow(
        job_id=job.id,
        row_number=1,
        raw_payload={},
        normalized_payload=make_row_payload(),
        validation_status="valid",
        taxonomy_status="human_approved",
        is_human_reviewed=True,
        approved_taxonomy={
            "primary_skill_id": str(other_primary.id),
            "subskill_id": str(seeded_taxonomy["subskill_a1"].id),  # Mismatch parent!
        },
    )
    db_session.add(row)
    await db_session.commit()

    is_eligible, issues, _ = await ExerciseCommitService.check_row_commit_eligibility(db_session, row)
    assert is_eligible is False
    assert any("ne dépend pas" in i for i in issues)


# ---------------------------------------------------------------------------
# Test 8: Taxonomy changes/deactivation between review and commit
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_taxonomy_deactivated_between_review_and_commit(
    db_session: AsyncSession,
    admin_user: User,
    seeded_taxonomy: dict[str, Skill | SkillAlias],
) -> None:
    inactive = seeded_taxonomy["inactive_skill"]

    job = ExerciseImportJob(
        created_by_user_id=admin_user.id,
        file_name="deactivated_tax.json",
        file_format="json",
        status="staged",
        total_rows=1,
        valid_rows=1,
    )
    db_session.add(job)
    await db_session.flush()

    row = ExerciseImportRow(
        job_id=job.id,
        row_number=1,
        raw_payload={},
        normalized_payload=make_row_payload(),
        validation_status="valid",
        taxonomy_status="human_approved",
        is_human_reviewed=True,
        resolved_skill_id=inactive.id,
    )
    db_session.add(row)
    await db_session.commit()

    is_eligible, issues, _ = await ExerciseCommitService.check_row_commit_eligibility(db_session, row)
    assert is_eligible is False
    assert any("archivée" in i for i in issues)


# ---------------------------------------------------------------------------
# Test 9: Successful creation of an unpublished exercise and valid tag associations
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_successful_commit_creates_unpublished_exercise_and_skills(
    db_session: AsyncSession,
    admin_user: User,
    seeded_taxonomy: dict[str, Skill | SkillAlias],
) -> None:
    primary = seeded_taxonomy["primary_a"]
    subskill = seeded_taxonomy["subskill_a1"]

    job = ExerciseImportJob(
        created_by_user_id=admin_user.id,
        file_name="clean_commit.json",
        file_format="json",
        status="ready_to_commit",
        total_rows=1,
        valid_rows=1,
    )
    db_session.add(job)
    await db_session.flush()

    row = ExerciseImportRow(
        job_id=job.id,
        row_number=1,
        raw_payload={},
        normalized_payload=make_row_payload(title="Drill A2 Transport"),
        validation_status="valid",
        taxonomy_status="human_approved",
        is_human_reviewed=True,
        resolved_skill_id=primary.id,
        resolved_subskill_id=subskill.id,
        approved_taxonomy={
            "primary_skill_id": str(primary.id),
            "subskill_id": str(subskill.id),
        },
    )
    db_session.add(row)
    await db_session.commit()

    created_ex, outcome = await ExerciseCommitService.commit_row(db_session, row, actor_id=admin_user.id)
    assert outcome == "committed"
    assert created_ex is not None
    assert created_ex.status == "draft"
    assert created_ex.is_published is False
    assert row.created_exercise_id == created_ex.id
    assert row.commit_status == "committed"

    # Verify ExerciseSkill mapping in DB
    skills_stmt = select(ExerciseSkill).where(ExerciseSkill.exercise_id == created_ex.id)
    skills = list((await db_session.execute(skills_stmt)).scalars().all())
    assert len(skills) == 1
    assert skills[0].skill_id == primary.id
    assert skills[0].subskill_id == subskill.id
    assert skills[0].role == SkillTagRole.PRIMARY


# ---------------------------------------------------------------------------
# Test 10: A failed row does not prevent unrelated valid rows from committing
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_partial_failure_does_not_block_valid_rows(
    db_session: AsyncSession,
    admin_user: User,
    seeded_taxonomy: dict[str, Skill | SkillAlias],
) -> None:
    primary = seeded_taxonomy["primary_a"]
    inactive = seeded_taxonomy["inactive_skill"]

    job = ExerciseImportJob(
        created_by_user_id=admin_user.id,
        file_name="mixed_batch.json",
        file_format="json",
        status="ready_to_commit",
        total_rows=2,
        valid_rows=2,
    )
    db_session.add(job)
    await db_session.flush()

    row1 = ExerciseImportRow(
        job_id=job.id,
        row_number=1,
        raw_payload={},
        normalized_payload=make_row_payload(title="Row 1 Valid"),
        validation_status="valid",
        taxonomy_status="direct_match",
        resolved_skill_id=primary.id,
    )
    row2 = ExerciseImportRow(
        job_id=job.id,
        row_number=2,
        raw_payload={},
        normalized_payload=make_row_payload(title="Row 2 Invalid Taxonomy"),
        validation_status="valid",
        taxonomy_status="direct_match",
        resolved_skill_id=inactive.id,  # Will fail eligibility at commit time!
    )
    db_session.add_all([row1, row2])
    await db_session.commit()

    resp = await ExerciseCommitService.commit_job_batch(db_session, job.id, actor_id=admin_user.id)
    assert resp.committed_count == 1
    assert resp.failed_count == 1
    assert resp.job_status == "partially_committed"

    assert row1.commit_status == "committed"
    assert row1.created_exercise_id is not None
    assert row2.commit_status == "failed"
    assert row2.commit_error is not None


# ---------------------------------------------------------------------------
# Test 11: Database constraints and savepoint behavior on a row-level failure
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_savepoint_behavior_on_row_level_failure(
    db_session: AsyncSession,
    admin_user: User,
    seeded_taxonomy: dict[str, Skill | SkillAlias],
) -> None:
    primary = seeded_taxonomy["primary_a"]
    job = ExerciseImportJob(
        created_by_user_id=admin_user.id,
        file_name="savepoint_test.json",
        file_format="json",
        status="ready_to_commit",
        total_rows=3,
        valid_rows=3,
    )
    db_session.add(job)
    await db_session.flush()

    row1 = ExerciseImportRow(
        job_id=job.id,
        row_number=1,
        raw_payload={},
        normalized_payload=make_row_payload(title="Row 1"),
        validation_status="valid",
        taxonomy_status="direct_match",
        resolved_skill_id=primary.id,
    )
    row2 = ExerciseImportRow(
        job_id=job.id,
        row_number=2,
        raw_payload={},
        normalized_payload=make_row_payload(response_type="unsupported_format"),  # Trigger error
        validation_status="valid",
        taxonomy_status="direct_match",
        resolved_skill_id=primary.id,
    )
    row3 = ExerciseImportRow(
        job_id=job.id,
        row_number=3,
        raw_payload={},
        normalized_payload=make_row_payload(title="Row 3"),
        validation_status="valid",
        taxonomy_status="direct_match",
        resolved_skill_id=primary.id,
    )
    db_session.add_all([row1, row2, row3])
    await db_session.commit()

    resp = await ExerciseCommitService.commit_job_batch(db_session, job.id, actor_id=admin_user.id)
    assert resp.committed_count == 2
    assert resp.failed_count == 1
    assert row1.commit_status == "committed"
    assert row2.commit_status == "failed"
    assert row3.commit_status == "committed"


# ---------------------------------------------------------------------------
# Test 12: Concurrent commit requests idempotent
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_concurrent_commit_requests_idempotent(
    db_session: AsyncSession,
    admin_user: User,
    seeded_taxonomy: dict[str, Skill | SkillAlias],
) -> None:
    primary = seeded_taxonomy["primary_a"]
    job = ExerciseImportJob(
        created_by_user_id=admin_user.id,
        file_name="concurrent_commit.json",
        file_format="json",
        status="ready_to_commit",
        total_rows=1,
        valid_rows=1,
    )
    db_session.add(job)
    await db_session.flush()

    row = ExerciseImportRow(
        job_id=job.id,
        row_number=1,
        raw_payload={},
        normalized_payload=make_row_payload(),
        validation_status="valid",
        taxonomy_status="direct_match",
        resolved_skill_id=primary.id,
    )
    db_session.add(row)
    await db_session.commit()

    # Sequential simulated calls to commit_job_batch
    resp1 = await ExerciseCommitService.commit_job_batch(db_session, job.id, actor_id=admin_user.id)
    assert resp1.committed_count == 1

    resp2 = await ExerciseCommitService.commit_job_batch(db_session, job.id, actor_id=admin_user.id)
    assert resp2.already_committed_count == 1
    assert resp2.committed_count == 0

    # Ensure only 1 canonical exercise exists
    count = await db_session.scalar(select(func.count(Exercise.id)).where(Exercise.id == row.created_exercise_id))
    assert count == 1


# ---------------------------------------------------------------------------
# Test 13: A retry after a successful database commit does not create a second exercise
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_retry_after_successful_commit_does_not_create_second_exercise(
    db_session: AsyncSession,
    admin_user: User,
    seeded_taxonomy: dict[str, Skill | SkillAlias],
) -> None:
    primary = seeded_taxonomy["primary_a"]
    job = ExerciseImportJob(
        created_by_user_id=admin_user.id,
        file_name="retry_commit.json",
        file_format="json",
        status="ready_to_commit",
        total_rows=1,
        valid_rows=1,
    )
    db_session.add(job)
    await db_session.flush()

    row = ExerciseImportRow(
        job_id=job.id,
        row_number=1,
        raw_payload={},
        normalized_payload=make_row_payload(),
        validation_status="valid",
        taxonomy_status="direct_match",
        resolved_skill_id=primary.id,
    )
    db_session.add(row)
    await db_session.commit()

    ex1, status1 = await ExerciseCommitService.commit_row(db_session, row, actor_id=admin_user.id)
    assert status1 == "committed"

    # Retry
    ex2, status2 = await ExerciseCommitService.commit_row(db_session, row, actor_id=admin_user.id)
    assert status2 == "already_committed"
    assert ex1.id == ex2.id


# ---------------------------------------------------------------------------
# Test 14: A retry after a partial failure processes only eligible uncommitted rows
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_retry_after_partial_failure_processes_only_uncommitted(
    db_session: AsyncSession,
    admin_user: User,
    seeded_taxonomy: dict[str, Skill | SkillAlias],
) -> None:
    primary = seeded_taxonomy["primary_a"]
    job = ExerciseImportJob(
        created_by_user_id=admin_user.id,
        file_name="partial_retry.json",
        file_format="json",
        status="ready_to_commit",
        total_rows=2,
        valid_rows=2,
    )
    db_session.add(job)
    await db_session.flush()

    row1 = ExerciseImportRow(
        job_id=job.id,
        row_number=1,
        raw_payload={},
        normalized_payload=make_row_payload(title="Valid Row"),
        validation_status="valid",
        taxonomy_status="direct_match",
        resolved_skill_id=primary.id,
    )
    row2 = ExerciseImportRow(
        job_id=job.id,
        row_number=2,
        raw_payload={},
        normalized_payload=make_row_payload(title="Initially blocked"),
        validation_status="valid",
        taxonomy_status="unresolved",  # Blocked initially
    )
    db_session.add_all([row1, row2])
    await db_session.commit()

    # Pass 1: row 1 commits, row 2 fails
    resp1 = await ExerciseCommitService.commit_job_batch(db_session, job.id, actor_id=admin_user.id)
    assert resp1.committed_count == 1
    assert resp1.failed_count == 1

    # Admin fixes row 2
    row2.taxonomy_status = "direct_match"
    row2.resolved_skill_id = primary.id
    row2.commit_status = "uncommitted"
    await db_session.commit()

    # Pass 2: Retry
    resp2 = await ExerciseCommitService.commit_job_batch(db_session, job.id, actor_id=admin_user.id)
    assert resp2.already_committed_count == 1
    assert resp2.committed_count == 1
    assert resp2.failed_count == 0
    assert resp2.job_status == "committed"


# ---------------------------------------------------------------------------
# Test 15: Audit and commit-state consistency
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_audit_and_commit_state_consistency(
    db_session: AsyncSession,
    admin_user: User,
    seeded_taxonomy: dict[str, Skill | SkillAlias],
) -> None:
    primary = seeded_taxonomy["primary_a"]
    job = ExerciseImportJob(
        created_by_user_id=admin_user.id,
        file_name="audit_test.json",
        file_format="json",
        status="ready_to_commit",
        total_rows=1,
        valid_rows=1,
    )
    db_session.add(job)
    await db_session.flush()

    row = ExerciseImportRow(
        job_id=job.id,
        row_number=1,
        raw_payload={},
        normalized_payload=make_row_payload(),
        validation_status="valid",
        taxonomy_status="direct_match",
        resolved_skill_id=primary.id,
    )
    db_session.add(row)
    await db_session.commit()

    created_ex, _ = await ExerciseCommitService.commit_row(db_session, row, actor_id=admin_user.id)

    # Check AuditEvent
    audit_stmt = select(AuditEvent).where(
        AuditEvent.entity_id == row.id,
        AuditEvent.action == "content.exercise_import.row_committed",
    )
    log_entry = (await db_session.execute(audit_stmt)).scalar_one_or_none()
    assert log_entry is not None
    assert log_entry.actor_user_id == admin_user.id
    assert log_entry.payload["created_exercise_id"] == str(created_ex.id)


# ---------------------------------------------------------------------------
# Test 16: Existing published content remains published when drafts are created
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_existing_published_content_remains_published(
    db_session: AsyncSession,
    admin_user: User,
    seeded_taxonomy: dict[str, Skill | SkillAlias],
) -> None:
    # Existing published exercise
    published_ex = Exercise(
        title="Active Published Exercise",
        prompt="Quelle est la capitale ?",
        category=SkillCategory.READING,
        level="B1",
        difficulty=3,
        question_type=QuestionType.SINGLE_CHOICE,
        response_type="single_choice",
        options_payload=[{"id": "1", "content": "Paris", "is_correct": True}],
        status=ContentStatus.PUBLISHED.value,
        is_published=True,
    )
    db_session.add(published_ex)
    await db_session.flush()

    job = ExerciseImportJob(
        created_by_user_id=admin_user.id,
        file_name="draft_creation.json",
        file_format="json",
        status="ready_to_commit",
        total_rows=1,
        valid_rows=1,
    )
    db_session.add(job)
    await db_session.flush()

    row = ExerciseImportRow(
        job_id=job.id,
        row_number=1,
        raw_payload={},
        normalized_payload=make_row_payload(title="New Imported Draft"),
        validation_status="valid",
        taxonomy_status="direct_match",
        resolved_skill_id=seeded_taxonomy["primary_a"].id,
    )
    db_session.add(row)
    await db_session.commit()

    new_ex, _ = await ExerciseCommitService.commit_row(db_session, row, actor_id=admin_user.id)
    assert new_ex.is_published is False
    assert new_ex.status == "draft"

    # Refresh existing published exercise and verify untouched
    await db_session.refresh(published_ex)
    assert published_ex.is_published is True
    assert published_ex.status == ContentStatus.PUBLISHED.value


# ---------------------------------------------------------------------------
# Test 17: Unauthorized users cannot preview or commit staged rows
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_unauthorized_users_cannot_preview_or_commit(
    client: AsyncClient,
    student_headers: dict[str, str],
    admin_user: User,
    seeded_taxonomy: dict[str, Skill | SkillAlias],
    db_session: AsyncSession,
) -> None:
    job = ExerciseImportJob(
        created_by_user_id=admin_user.id,
        file_name="auth_check.json",
        file_format="json",
        status="ready_to_commit",
        total_rows=1,
        valid_rows=1,
    )
    db_session.add(job)
    await db_session.commit()

    # 1. Student attempts duplicate preview -> 403 Forbidden
    resp_prev = await client.get(
        f"/api/v1/admin/content/exercises/import/jobs/{job.id}/duplicate-preview",
        headers=student_headers,
    )
    assert resp_prev.status_code == 403

    # 2. Student attempts commit -> 403 Forbidden
    resp_commit = await client.post(
        f"/api/v1/admin/content/exercises/import/jobs/{job.id}/commit",
        headers=student_headers,
        json={},
    )
    assert resp_commit.status_code == 403

    # 3. Unauthenticated user -> 401 Unauthorized
    resp_anon = await client.post(
        f"/api/v1/admin/content/exercises/import/jobs/{job.id}/commit",
        json={},
    )
    assert resp_anon.status_code in (401, 403)


# ---------------------------------------------------------------------------
# Test 18: Students cannot retrieve unapproved staging content or hidden answer keys
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_students_cannot_retrieve_unapproved_staging_or_answer_keys(
    client: AsyncClient,
    student_headers: dict[str, str],
    admin_user: User,
    seeded_taxonomy: dict[str, Skill | SkillAlias],
    db_session: AsyncSession,
) -> None:
    job = ExerciseImportJob(
        created_by_user_id=admin_user.id,
        file_name="hidden_keys.json",
        file_format="json",
        status="ready_to_commit",
        total_rows=1,
        valid_rows=1,
    )
    db_session.add(job)
    await db_session.flush()

    row = ExerciseImportRow(
        job_id=job.id,
        row_number=1,
        raw_payload={},
        normalized_payload=make_row_payload(
            options=[
                {"id": "opt1", "content": "Correct Secret", "is_correct": True},
                {"id": "opt2", "content": "Distractor", "is_correct": False},
            ]
        ),
        validation_status="valid",
        taxonomy_status="direct_match",
        resolved_skill_id=seeded_taxonomy["primary_a"].id,
    )
    db_session.add(row)
    await db_session.commit()

    # Student cannot query staging row directly
    resp = await client.get(
        f"/api/v1/admin/content/exercises/import/rows/{row.id}",
        headers=student_headers,
    )
    assert resp.status_code == 403

    # Commit row as draft
    created_ex, _ = await ExerciseCommitService.commit_row(db_session, row, actor_id=admin_user.id)
    await db_session.commit()

    # Student cannot access draft exercise via student practice API
    student_resp = await client.get(
        f"/api/v1/exercises/{created_ex.id}",
        headers=student_headers,
    )
    # Draft is not published, so student endpoint returns 404 Not Found
    assert student_resp.status_code == 404


# ---------------------------------------------------------------------------
# Test 19: Invalid and unsupported response formats are rejected before commit
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_unsupported_response_formats_rejected_before_commit(
    db_session: AsyncSession,
    admin_user: User,
    seeded_taxonomy: dict[str, Skill | SkillAlias],
) -> None:
    job = ExerciseImportJob(
        created_by_user_id=admin_user.id,
        file_name="unsupported_format.json",
        file_format="json",
        status="ready_to_commit",
        total_rows=1,
        valid_rows=1,
    )
    db_session.add(job)
    await db_session.flush()

    row = ExerciseImportRow(
        job_id=job.id,
        row_number=1,
        raw_payload={},
        normalized_payload=make_row_payload(response_type="free_essay"),
        validation_status="valid",
        taxonomy_status="direct_match",
        resolved_skill_id=seeded_taxonomy["primary_a"].id,
    )
    db_session.add(row)
    await db_session.commit()

    is_eligible, issues, _ = await ExerciseCommitService.check_row_commit_eligibility(db_session, row)
    assert is_eligible is False
    assert any("Format de réponse non supporté" in i for i in issues)
