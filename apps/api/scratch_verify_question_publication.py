import asyncio
import json
import uuid
from collections import Counter
from pathlib import Path

from sqlalchemy import func, select

from app.core.database import Base, async_session_factory, engine
from app.modules.admin.diagnostic_staging import _digest
from app.modules.admin.models import QuestionVersion
from app.modules.assessments.bank_models import StimulusVersion
from app.modules.assessments.models import Question, QuestionSkillTag, QuestionValidation, Skill

ROOT = Path(
    "C:/Users/MSI/.codex/visualizations/2026/11/16/01a1e4c0-7f93-7371-b01f-c36e5516a7b0/question-publication-2026-11-20"
)


async def run():
    try:
        applied = json.loads((ROOT / "applied.json").read_text(encoding="utf-8"))
        assert applied["complete"] and applied["outcomes"] == {"published": 214}
        baseline = json.loads((ROOT / "protected-before.json").read_text(encoding="utf-8"))
        before_content = json.loads(
            (ROOT / "publication-content-before.json").read_text(encoding="utf-8")
        )
        async with async_session_factory() as db:
            protected = {}
            for name in baseline["tables"]:
                if name.startswith("original_"):
                    continue
                protected[name] = await _digest(db, Base.metadata.tables[name])
            protected["original_question_versions"] = await _digest(
                db,
                QuestionVersion.__table__,
                QuestionVersion.id.in_([uuid.UUID(i) for i in baseline["question_version_ids"]]),
            )
            protected["original_stimulus_versions"] = await _digest(
                db,
                StimulusVersion.__table__,
                StimulusVersion.id.in_([uuid.UUID(i) for i in baseline["stimulus_version_ids"]]),
            )
            current_content = {
                "question_content": await _digest(
                    db,
                    Question.__table__,
                    exclude_columns={
                        "status",
                        "version",
                        "updated_at",
                        "updated_by_user_id",
                        "is_live_delivered",
                    },
                ),
                "options": await _digest(db, Base.metadata.tables["question_options"]),
                "targets": await _digest(db, Base.metadata.tables["question_skill_tags"]),
                "documents": await _digest(db, Base.metadata.tables["stimuli"]),
            }
            statuses = {
                s: n
                for s, n in (
                    await db.execute(
                        select(Question.status, func.count()).group_by(Question.status)
                    )
                ).all()
            }
            snapshots = (
                await db.execute(
                    select(Question.id, Question.version, QuestionVersion.snapshot_payload)
                    .join(
                        QuestionVersion,
                        (QuestionVersion.question_id == Question.id)
                        & (QuestionVersion.version == Question.version),
                    )
                    .where(Question.status == "published")
                )
            ).all()
            latest = select(
                QuestionValidation.question_id,
                QuestionValidation.blocking_error_count,
                func.row_number()
                .over(
                    partition_by=QuestionValidation.question_id,
                    order_by=(QuestionValidation.checked_at.desc(), QuestionValidation.id.desc()),
                )
                .label("rank"),
            ).subquery()
            latest_rows = (
                await db.execute(
                    select(latest.c.question_id, latest.c.blocking_error_count).where(
                        latest.c.rank == 1
                    )
                )
            ).all()
            tag_versions = (
                await db.scalars(
                    select(Skill.taxonomy_version_id).join(
                        QuestionSkillTag, QuestionSkillTag.skill_id == Skill.id
                    )
                )
            ).all()
            warnings = dict(
                Counter(w["code"] for item in applied["items"] for w in item["warnings"])
            )
            report = {
                "questions": 214,
                "statuses": statuses,
                "published_current_snapshots": len(snapshots),
                "snapshots_marked_published": all(
                    row.snapshot_payload["status"] == "published"
                    and row.snapshot_payload["version"] == row.version
                    for row in snapshots
                ),
                "latest_validation_records": len(latest_rows),
                "latest_blocking_errors": sum(row.blocking_error_count for row in latest_rows),
                "v2_tag_assignments": len(tag_versions),
                "all_tags_v2": all(
                    str(v) == "f8f352b8-f56f-4ed3-bf7d-e74c2fb8a8b1" for v in tag_versions
                ),
                "original_history_and_group_pins_unchanged": protected == baseline["tables"],
                "publication_content_unchanged_after_approved_corrections": current_content
                == before_content,
                "nonblocking_warning_codes": warnings,
                "approved_corrections": 5,
                "backend_tests": 78,
                "protected_after": protected,
                "content_after": current_content,
            }
            (ROOT / "verification.json").write_text(
                json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            print(
                json.dumps(
                    {
                        k: v
                        for k, v in report.items()
                        if k not in ["protected_after", "content_after"]
                    }
                )
            )
            assert (
                statuses == {"published": 214}
                and len(snapshots) == 214
                and len(latest_rows) == 214
                and report["latest_blocking_errors"] == 0
                and report["all_tags_v2"]
                and report["original_history_and_group_pins_unchanged"]
                and report["publication_content_unchanged_after_approved_corrections"]
            )
    finally:
        await engine.dispose()


asyncio.run(run())
