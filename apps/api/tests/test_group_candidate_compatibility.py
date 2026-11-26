"""Tag-only revisions preserve document bundles; changed candidate content does not."""

import copy

import pytest
from sqlalchemy import select

from app.modules.admin.bank_service import BankContentService
from app.modules.admin.models import QuestionVersion
from app.modules.admin.schemas import AdminStimulusCreate
from app.modules.assessments.candidate_context import group_contexts
from tests.test_question_bank_foundation import group_payload, question, stimulus_payload


@pytest.mark.asyncio
async def test_group_context_survives_tags_but_rejects_changed_question(db_session):
    stimulus = await BankContentService.create_stimulus(
        db_session, AdminStimulusCreate(**stimulus_payload())
    )
    item = await question(db_session, stimulus)
    await BankContentService.write_group(db_session, group_payload(stimulus, [item]))
    original = await db_session.scalar(
        select(QuestionVersion).where(
            QuestionVersion.question_id == item.id, QuestionVersion.version == 1
        )
    )
    base = {
        column.name: copy.deepcopy(getattr(original, column.name))
        for column in QuestionVersion.__table__.columns
        if column.name not in {"id", "version", "snapshot_payload", "created_at"}
    }
    revision = copy.deepcopy(original.snapshot_payload)
    revision["version"] = 2
    revision["skill_tags"] = [{"skill_id": "new-tag"}]
    db_session.add(QuestionVersion(**base, version=2, snapshot_payload=revision))
    item.version = 2
    await db_session.flush()
    selection = await group_contexts(db_session, [item], selection_only=True)
    assert selection[str(item.id)]["questions"][0]["version"] == 2
    public = await group_contexts(db_session, [item])
    assert public[str(item.id)]["stimuli"][0]["snapshot"]["content_text"] == stimulus.content_text
    changed = copy.deepcopy(revision)
    changed["prompt"] = "A different question requires editorial assembly."
    db_session.add(QuestionVersion(**base, version=3, snapshot_payload=changed))
    item.version = 3
    await db_session.flush()
    assert await group_contexts(db_session, [item], selection_only=True) == {}
