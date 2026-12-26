"""Assessment authoring and operational tracking over the shared assessment engine."""

import datetime
import uuid

from sqlalchemy import ColumnElement, String, and_, case, cast, delete, func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppException
from app.modules.admin.assessment_schemas import (
    AssessmentPage,
    AssessmentRow,
    AssessmentSettings,
    AttemptTrackingPage,
    AttemptTrackingRow,
    BankQuestionPage,
    BankQuestionRow,
    SectionPage,
    SectionRow,
    SectionSettings,
    VersionPage,
    VersionRow,
)
from app.modules.admin.enums import ContentStatus
from app.modules.admin.models import AssessmentVersion, QuestionVersion
from app.modules.admin.schemas import AdminAssessmentCreate
from app.modules.admin.service import AdminContentService, AuditService, PublishingValidationEngine
from app.modules.assessments.diagnostic_policy import as_utc
from app.modules.assessments.enums import AssessmentType, AttemptStatus
from app.modules.assessments.models import (
    Assessment,
    AssessmentSection,
    AssessmentSectionQuestion,
    Attempt,
    AttemptAnswer,
    AttemptScore,
    Question,
    Stimulus,
    TaskType,
)
from app.modules.users.models import User


def utc_now():
    return datetime.datetime.now(datetime.UTC)


async def definition(db: AsyncSession, assessment_id: uuid.UUID, *, edit=False) -> Assessment:
    stmt = select(Assessment).where(Assessment.id == assessment_id)
    if edit:
        stmt = stmt.with_for_update()
    row = await db.scalar(stmt)
    if row is None:
        raise AppException("Évaluation introuvable.", "ASSESSMENT_NOT_FOUND", 404)
    if row.is_diagnostic:
        raise AppException(
            "Utilisez la configuration dédiée au diagnostic de lecture.",
            "USE_DIAGNOSTIC_SETUP",
            409,
        )
    if edit:
        await require_editable(db, row)
    return row


async def require_editable(db: AsyncSession, row: Assessment) -> None:
    fresh = await db.scalar(
        select(Assessment)
        .where(Assessment.id == row.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if fresh is None:
        raise AppException("Évaluation introuvable.", "ASSESSMENT_NOT_FOUND", 404)
    row = fresh
    attempts = await db.scalar(select(Attempt.id).where(Attempt.assessment_id == row.id).limit(1))
    if row.is_published or row.status not in ("draft", "rejected") or attempts:
        raise AppException(
            "Cette version est figée. Créez une nouvelle version pour la modifier.",
            "IMMUTABLE_CONTENT",
            409,
        )


async def changed(db, row, actor_id, action, payload):
    row.updated_at = utc_now()
    row.updated_by_user_id = actor_id
    if row.status == "rejected":
        row.status = "draft"
    await AuditService.log_event(
        db=db,
        actor_user_id=actor_id,
        action=action,
        entity_type="assessment",
        entity_id=row.id,
        payload=payload,
    )
    await db.flush()


def effective_status():
    return case(
        (
            and_(
                Attempt.status.in_([AttemptStatus.STARTED, AttemptStatus.CREATED]),
                Attempt.expires_at <= utc_now(),
            ),
            literal("expired"),
        ),
        else_=func.lower(cast(Attempt.status, String)),
    )


def summary_query():
    sections = (
        select(func.count(AssessmentSection.id))
        .where(AssessmentSection.assessment_id == Assessment.id)
        .correlate(Assessment)
        .scalar_subquery()
    )
    questions = (
        select(func.count(AssessmentSectionQuestion.id))
        .join(
            AssessmentSection,
            AssessmentSection.id == AssessmentSectionQuestion.assessment_section_id,
        )
        .where(AssessmentSection.assessment_id == Assessment.id)
        .correlate(Assessment)
        .scalar_subquery()
    )
    attempts = (
        select(func.count(Attempt.id))
        .where(Attempt.assessment_id == Assessment.id)
        .correlate(Assessment)
        .scalar_subquery()
    )
    active = (
        select(func.count(Attempt.id))
        .where(Attempt.assessment_id == Assessment.id, effective_status() == "started")
        .correlate(Assessment)
        .scalar_subquery()
    )
    completed = (
        select(func.count(Attempt.id))
        .where(Attempt.assessment_id == Assessment.id, Attempt.status == AttemptStatus.SUBMITTED)
        .correlate(Assessment)
        .scalar_subquery()
    )
    average = (
        select(func.avg(AttemptScore.percentage))
        .join(Attempt, Attempt.id == AttemptScore.attempt_id)
        .where(Attempt.assessment_id == Assessment.id, Attempt.status == AttemptStatus.SUBMITTED)
        .correlate(Assessment)
        .scalar_subquery()
    )
    return select(Assessment, sections, questions, attempts, active, completed, average)


def summary_response(result) -> AssessmentRow:
    row, sections, questions, attempts, active, completed, average = result
    return AssessmentRow(
        template_config=row.template_config,
        id=row.id,
        forked_from_id=row.forked_from_id,
        title=row.title,
        description=row.description,
        assessment_type=row.assessment_type,
        duration_seconds=row.duration_seconds,
        navigation_policy=row.navigation_policy,
        scoring_policy=row.scoring_policy,
        max_attempts=row.max_attempts,
        pass_percentage=row.pass_percentage,
        status=row.status,
        is_published=row.is_published,
        version=row.version,
        section_count=len({c["section"] for c in row.template_config["cells"]})
        if row.template_config
        else sections,
        question_count=sum(c["count"] for c in row.template_config["cells"])
        if row.template_config
        else questions,
        attempt_count=attempts,
        active_attempts=active,
        completed_attempts=completed,
        average_percentage=round(average, 2) if average is not None else None,
        editable=not row.is_published and row.status in ("draft", "rejected") and attempts == 0,
        updated_at=as_utc(row.updated_at),
    )


async def detail(db, assessment_id) -> AssessmentRow:
    await definition(db, assessment_id)
    return summary_response(
        (await db.execute(summary_query().where(Assessment.id == assessment_id))).one()
    )


async def list_assessments(
    db, *, q=None, status=None, assessment_type=None, page=1, page_size=20
) -> AssessmentPage:
    filters: list[ColumnElement[bool]] = [Assessment.is_diagnostic.is_(False)]
    if q:
        filters.append(Assessment.title.icontains(q, autoescape=True))
    if assessment_type:
        filters.append(Assessment.assessment_type == assessment_type)
    counts = dict(
        (
            await db.execute(
                select(Assessment.status, func.count()).where(*filters).group_by(Assessment.status)
            )
        )
        .tuples()
        .all()
    )
    if status:
        filters.append(Assessment.status == status.value)
    total = await db.scalar(select(func.count()).select_from(Assessment).where(*filters)) or 0
    rows = (
        await db.execute(
            summary_query()
            .where(*filters)
            .order_by(Assessment.updated_at.desc(), Assessment.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    return AssessmentPage(
        items=[summary_response(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
        status_counts=counts,
    )


async def create(db, payload: AssessmentSettings, actor_id):
    row = await AdminContentService.create_assessment(
        db,
        AdminAssessmentCreate(**payload.model_dump(), status=ContentStatus.DRAFT),
        actor_id=actor_id,
    )
    return await detail(db, row.id)


async def update(db, assessment_id, payload: AssessmentSettings, actor_id):
    row = await definition(db, assessment_id, edit=True)
    # Draft-only settings; changing a modality cannot strand incompatible bank items.
    count = await db.scalar(
        select(func.count(AssessmentSectionQuestion.id))
        .join(AssessmentSection)
        .where(AssessmentSection.assessment_id == row.id)
    )
    if (count or row.template_config) and payload.assessment_type != row.assessment_type:
        raise AppException(
            "Retirez les questions avant de changer le type d’évaluation.",
            "ASSESSMENT_TYPE_IN_USE",
            409,
        )
    for key, value in payload.model_dump().items():
        setattr(row, key, value)
    await changed(db, row, actor_id, "assessment.settings", {"title": row.title})
    return await detail(db, row.id)


async def clone_definition(db, assessment_id, actor_id=None):
    source = await definition(db, assessment_id)
    # Lock the source while making a reproducible copy; never unpublish it here.
    source = await db.scalar(
        select(Assessment)
        .where(Assessment.id == source.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    # Legacy seed definitions may be public without a publication snapshot.
    # Freeze valid sources before copying so their v1 history is not lost.
    if source.is_published and not await db.scalar(
        select(AssessmentVersion.id).where(
            AssessmentVersion.assessment_id == source.id,
            AssessmentVersion.version == source.version,
        )
    ):
        valid, _, _ = await PublishingValidationEngine.validate_assessment(db, source.id)
        if valid:
            await AdminContentService.publish_assessment(db, source.id, actor_id)
    fields = {key: getattr(source, key) for key in AssessmentSettings.model_fields}
    clone = Assessment(
        **fields,
        template_config=source.template_config,
        forked_from_id=source.id,
        version=source.version + 1,
        status="draft",
        is_published=False,
        is_diagnostic=False,
        created_by_user_id=actor_id,
        updated_by_user_id=actor_id,
    )
    db.add(clone)
    await db.flush()
    sections = list(
        (
            await db.scalars(
                select(AssessmentSection)
                .where(AssessmentSection.assessment_id == source.id)
                .order_by(AssessmentSection.order_index)
            )
        ).all()
    )
    mapping = {}
    for section in sections:
        copy = AssessmentSection(
            assessment_id=clone.id,
            title=section.title,
            instructions=section.instructions,
            passage_text=section.passage_text,
            media_url=section.media_url,
            duration_seconds=section.duration_seconds,
            order_index=section.order_index,
        )
        db.add(copy)
        await db.flush()
        mapping[section.id] = copy.id
    if mapping:
        associations = (
            await db.scalars(
                select(AssessmentSectionQuestion).where(
                    AssessmentSectionQuestion.assessment_section_id.in_(mapping)
                )
            )
        ).all()
        db.add_all(
            [
                AssessmentSectionQuestion(
                    assessment_section_id=mapping[a.assessment_section_id],
                    question_id=a.question_id,
                    order_index=a.order_index,
                    points_override=a.points_override,
                    question_version_id=a.question_version_id,
                )
                for a in associations
            ]
        )
    await changed(
        db,
        clone,
        actor_id,
        "content.fork_version",
        {"source_assessment_id": str(source.id), "version": clone.version},
    )
    return clone


async def section_record(db, assessment_id, section_id, *, edit=False):
    row = await definition(db, assessment_id, edit=edit)
    section = await db.scalar(
        select(AssessmentSection).where(
            AssessmentSection.id == section_id, AssessmentSection.assessment_id == row.id
        )
    )
    if section is None:
        raise AppException("Section introuvable dans cette évaluation.", "SECTION_NOT_FOUND", 404)
    return row, section


async def list_sections(db, assessment_id, *, page=1, page_size=20):
    await definition(db, assessment_id)
    count = (
        select(func.count(AssessmentSectionQuestion.id))
        .where(AssessmentSectionQuestion.assessment_section_id == AssessmentSection.id)
        .correlate(AssessmentSection)
        .scalar_subquery()
    )
    rows = (
        await db.execute(
            select(AssessmentSection, count)
            .where(AssessmentSection.assessment_id == assessment_id)
            .order_by(AssessmentSection.order_index, AssessmentSection.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    total = (
        await db.scalar(
            select(func.count(AssessmentSection.id)).where(
                AssessmentSection.assessment_id == assessment_id
            )
        )
        or 0
    )
    return SectionPage(
        items=[
            SectionRow(
                id=s.id,
                title=s.title,
                instructions=s.instructions,
                passage_text=s.passage_text,
                duration_seconds=s.duration_seconds,
                order_index=s.order_index,
                question_count=n,
            )
            for s, n in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


async def save_section(db, assessment_id, payload: SectionSettings, actor_id, section_id=None):
    if section_id:
        row, section = await section_record(db, assessment_id, section_id, edit=True)
    else:
        row = await definition(db, assessment_id, edit=True)
        if row.template_config:
            raise AppException("Ce test utilise un modèle.", "TEMPLATE_IN_USE", 409)
        next_index = await db.scalar(
            select(func.max(AssessmentSection.order_index)).where(
                AssessmentSection.assessment_id == row.id
            )
        )
        section = AssessmentSection(
            assessment_id=row.id, order_index=0 if next_index is None else next_index + 1
        )
        db.add(section)
    for key, value in payload.model_dump().items():
        setattr(section, key, value)
    await db.flush()
    await changed(db, row, actor_id, "assessment.section.save", {"section_id": str(section.id)})
    return section.id


async def remove_section(db, assessment_id, section_id, actor_id):
    row, section = await section_record(db, assessment_id, section_id, edit=True)
    await db.execute(
        delete(AssessmentSectionQuestion).where(
            AssessmentSectionQuestion.assessment_section_id == section.id
        )
    )
    await db.delete(section)
    await changed(db, row, actor_id, "assessment.section.remove", {"section_id": str(section_id)})


def modality_expression():
    return func.coalesce(Stimulus.modality, TaskType.modality, literal("reading"))


def bank_query():
    return (
        select(Question, modality_expression(), Stimulus.title, QuestionVersion.id)
        .outerjoin(Stimulus, Stimulus.id == Question.stimulus_id)
        .outerjoin(TaskType, TaskType.id == Question.task_type_id)
        .join(
            QuestionVersion,
            and_(
                QuestionVersion.question_id == Question.id,
                QuestionVersion.version == Question.version,
            ),
        )
        .where(
            Question.status == "published",
            Question.response_type == "single_choice",
            modality_expression().in_(["reading", "listening"]),
        )
    )


async def bank_questions(db, assessment_id, *, q=None, modality=None, page=1, page_size=20):
    row = await definition(db, assessment_id)
    query = bank_query()
    query = (
        query.where(modality_expression() == row.assessment_type.value)
        if row.assessment_type != AssessmentType.MIXED
        else query
    )
    if modality:
        query = query.where(modality_expression() == modality)
    if q:
        query = query.where(Question.prompt.icontains(q, autoescape=True))
    attached = (
        select(AssessmentSectionQuestion.question_id)
        .join(AssessmentSection)
        .where(AssessmentSection.assessment_id == row.id)
    )
    query = query.where(Question.id.notin_(attached))
    total = await db.scalar(select(func.count()).select_from(query.subquery())) or 0
    records = (
        await db.execute(
            query.order_by(Question.target_cefr, Question.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    return BankQuestionPage(
        items=[
            BankQuestionRow(
                id=q.id,
                prompt=q.prompt,
                level=q.target_cefr or q.level,
                difficulty=q.difficulty,
                points=q.points,
                modality=m,
                stimulus_title=title,
                question_version_id=version,
            )
            for q, m, title, version in records
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


async def attach_questions(db, assessment_id, section_id, question_ids, actor_id):
    row, _section = await section_record(db, assessment_id, section_id, edit=True)
    await db.execute(
        select(Question.id)
        .where(Question.id.in_(question_ids))
        .order_by(Question.id)
        .with_for_update()
    )
    records = (await db.execute(bank_query().where(Question.id.in_(question_ids)))).all()
    by_id = {q.id: (q, m, v) for q, m, _t, v in records}
    if len(by_id) != len(question_ids):
        raise AppException(
            "Sélectionnez des questions publiées à choix unique disposant d’une version figée.",
            "QUESTION_NOT_DELIVERABLE",
            422,
        )
    if row.assessment_type != AssessmentType.MIXED and any(
        m != row.assessment_type.value for _q, m, _v in by_id.values()
    ):
        raise AppException(
            "La modalité des questions ne correspond pas à l’évaluation.",
            "QUESTION_MODALITY_MISMATCH",
            422,
        )
    attached = set(
        (
            await db.scalars(
                select(AssessmentSectionQuestion.question_id)
                .join(AssessmentSection)
                .where(AssessmentSection.assessment_id == row.id)
            )
        ).all()
    )
    if attached.intersection(question_ids):
        raise AppException(
            "Une question est déjà présente dans cette évaluation.",
            "QUESTION_ALREADY_ATTACHED",
            409,
        )
    maximum = await db.scalar(
        select(func.max(AssessmentSectionQuestion.order_index)).where(
            AssessmentSectionQuestion.assessment_section_id == section_id
        )
    )
    start = 0 if maximum is None else maximum + 1
    db.add_all(
        [
            AssessmentSectionQuestion(
                assessment_section_id=section_id,
                question_id=qid,
                question_version_id=by_id[qid][2],
                order_index=start + i,
            )
            for i, qid in enumerate(question_ids)
        ]
    )
    await changed(
        db,
        row,
        actor_id,
        "assessment.questions.attach",
        {"section_id": str(section_id), "question_ids": [str(q) for q in question_ids]},
    )


async def section_questions(db, assessment_id, section_id, *, page=1, page_size=20):
    await section_record(db, assessment_id, section_id)
    query = (
        select(
            AssessmentSectionQuestion, Question, Stimulus.modality, Stimulus.title, QuestionVersion
        )
        .join(Question, Question.id == AssessmentSectionQuestion.question_id)
        .outerjoin(Stimulus, Stimulus.id == Question.stimulus_id)
        .outerjoin(
            QuestionVersion, QuestionVersion.id == AssessmentSectionQuestion.question_version_id
        )
        .where(AssessmentSectionQuestion.assessment_section_id == section_id)
    )
    total = await db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = (
        await db.execute(
            query.order_by(AssessmentSectionQuestion.order_index, AssessmentSectionQuestion.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    items = []
    for a, q, modality, title, version in rows:
        snap = version.snapshot_payload if version and version.snapshot_payload else {}
        items.append(
            BankQuestionRow(
                id=q.id,
                prompt=snap.get("prompt", q.prompt),
                level=snap.get("target_cefr") or snap.get("level") or q.level,
                difficulty=snap.get("difficulty", q.difficulty),
                points=snap.get("points", q.points),
                modality=modality,
                stimulus_title=title,
                order_index=a.order_index,
                question_version_id=a.question_version_id,
            )
        )
    return BankQuestionPage(items=items, total=total, page=page, page_size=page_size)


async def remove_question(db, assessment_id, section_id, question_id, actor_id):
    row, _ = await section_record(db, assessment_id, section_id, edit=True)
    association = await db.scalar(
        select(AssessmentSectionQuestion).where(
            AssessmentSectionQuestion.assessment_section_id == section_id,
            AssessmentSectionQuestion.question_id == question_id,
        )
    )
    if association is None:
        raise AppException("Question absente de cette section.", "QUESTION_NOT_ATTACHED", 404)
    await db.delete(association)
    await changed(
        db,
        row,
        actor_id,
        "assessment.question.detach",
        {"question_id": str(question_id), "section_id": str(section_id)},
    )


async def move_item(db, assessment_id, item_id, direction, actor_id, section_id=None):
    row = await definition(db, assessment_id, edit=True)
    if section_id:
        await section_record(db, assessment_id, section_id)
        items = list(
            (
                await db.scalars(
                    select(AssessmentSectionQuestion)
                    .where(AssessmentSectionQuestion.assessment_section_id == section_id)
                    .order_by(AssessmentSectionQuestion.order_index, AssessmentSectionQuestion.id)
                )
            ).all()
        )
        index = next((i for i, a in enumerate(items) if a.question_id == item_id), None)
    else:
        items = list(
            (
                await db.scalars(
                    select(AssessmentSection)
                    .where(AssessmentSection.assessment_id == assessment_id)
                    .order_by(AssessmentSection.order_index, AssessmentSection.id)
                )
            ).all()
        )
        index = next((i for i, a in enumerate(items) if a.id == item_id), None)
    if index is None:
        raise AppException("Élément introuvable dans cette évaluation.", "NOT_FOUND", 404)
    target = index + (-1 if direction == "up" else 1)
    if 0 <= target < len(items):
        items[index], items[target] = items[target], items[index]
        for i, item in enumerate(items):
            item.order_index = i
        await changed(
            db,
            row,
            actor_id,
            "assessment.reorder",
            {"item_id": str(item_id), "direction": direction},
        )


async def tracking(db, assessment_id, *, q=None, status=None, page=1, page_size=20):
    assessment = await definition(db, assessment_id)
    effective = effective_status()
    filters: list[ColumnElement[bool]] = [Attempt.assessment_id == assessment_id]
    if q:
        filters.append(User.email.icontains(q, autoescape=True))
    base = (
        select(
            Attempt, User.email, AttemptScore.percentage, AttemptScore.estimated_level, effective
        )
        .outerjoin(User, User.id == Attempt.user_id)
        .outerjoin(AttemptScore, AttemptScore.attempt_id == Attempt.id)
        .where(*filters)
    )
    counts = dict(
        (
            await db.execute(
                select(effective, func.count())
                .select_from(Attempt)
                .outerjoin(User, User.id == Attempt.user_id)
                .where(*filters)
                .group_by(effective)
            )
        )
        .tuples()
        .all()
    )
    if status:
        base = base.where(effective == status.value)
    total = await db.scalar(select(func.count()).select_from(base.subquery())) or 0
    answered = (
        select(func.count(AttemptAnswer.id))
        .where(AttemptAnswer.attempt_id == Attempt.id)
        .correlate(Attempt)
        .scalar_subquery()
    )
    records = (
        await db.execute(
            base.add_columns(answered)
            .order_by(Attempt.started_at.desc(), Attempt.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    question_count = (await detail(db, assessment.id)).question_count
    return AttemptTrackingPage(
        items=[
            AttemptTrackingRow(
                id=a.id,
                learner_email=email,
                learner_name=None,
                status=state,
                started_at=as_utc(a.started_at) if a.started_at else None,
                expires_at=as_utc(a.expires_at) if a.expires_at else None,
                submitted_at=as_utc(a.submitted_at) if a.submitted_at else None,
                answered_count=n,
                question_count=question_count,
                score_percentage=percentage,
                estimated_level=level,
                version=a.assessment_version,
            )
            for a, email, percentage, level, state, n in records
        ],
        total=total,
        page=page,
        page_size=page_size,
        status_counts=counts,
    )


async def versions(db, assessment_id, *, page=1, page_size=20):
    await definition(db, assessment_id)
    lineage = (
        select(Assessment.id, Assessment.forked_from_id)
        .where(Assessment.id == assessment_id)
        .cte("assessment_lineage", recursive=True)
    )
    lineage = lineage.union_all(
        select(Assessment.id, Assessment.forked_from_id).join(
            lineage, Assessment.id == lineage.c.forked_from_id
        )
    )
    query = select(AssessmentVersion).where(
        AssessmentVersion.assessment_id.in_(select(lineage.c.id))
    )
    total = await db.scalar(select(func.count()).select_from(query.subquery())) or 0
    records = (
        await db.scalars(
            query.order_by(AssessmentVersion.created_at.desc(), AssessmentVersion.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    return VersionPage(
        items=[
            VersionRow(
                id=v.id,
                assessment_id=v.assessment_id,
                version=v.version,
                title=v.title,
                created_at=as_utc(v.created_at),
                section_count=len({c["section"] for c in v.template_config["cells"]})
                if v.template_config
                else len(v.sections_snapshot or []),
                question_count=sum(c["count"] for c in v.template_config["cells"])
                if v.template_config
                else sum(len(s.get("questions", [])) for s in (v.sections_snapshot or [])),
            )
            for v in records
        ],
        total=total,
        page=page,
        page_size=page_size,
    )
