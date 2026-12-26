"""Candidate documents and assembly units from immutable bank group revisions."""

import copy
import json
import re
import uuid

from sqlalchemy import Text, cast, column, func, select, tuple_
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, array

from app.modules.admin.bank_import_mapping import public_text
from app.modules.admin.bank_service import student_stimulus
from app.modules.admin.models import QuestionVersion
from app.modules.assessments.bank_models import QuestionGroupQuestion, QuestionGroupVersion
from app.modules.assessments.candidate_media import candidate_option_images
from app.modules.assessments.schemas import QuestionStudentResponse

TAG_REVISION_FIELDS = (
    "status",
    "version",
    "changelog",
    "skill_tags",
    "snapshot_schema_version",
    "taxonomy_version_id",
    "task_code",
    "section",
    "modality",
    "stimulus_id",
    "stimulus_version_id",
    "is_live_delivered",
    "snapshot_timestamp",
)


def _candidate_signature(snapshot):
    if not snapshot:
        return None
    if isinstance(snapshot, str):
        snapshot = json.loads(snapshot)
    return json.dumps(
        {key: value for key, value in snapshot.items() if key not in TAG_REVISION_FIELDS},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _sql_candidate_signature(snapshot):
    normalized = cast(snapshot, JSONB).op("-")(cast(array(list(TAG_REVISION_FIELDS)), ARRAY(Text)))
    return func.encode(func.sha256(func.convert_to(cast(normalized, Text), "UTF8")), "hex")


async def group_contexts(db, questions, *, selection_only=False):
    """Reuse immutable documents across tag-only revisions; changed content never matches."""
    identities = {str(q.id): q.version for q in questions}
    if not identities:
        return {}
    postgres = db.get_bind().dialect.name == "postgresql"
    version_payload = (
        _sql_candidate_signature(QuestionVersion.snapshot_payload)
        if postgres
        else QuestionVersion.snapshot_payload
    )
    versions = (
        await db.execute(
            select(QuestionVersion.question_id, version_payload.label("signature")).where(
                tuple_(QuestionVersion.question_id, QuestionVersion.version).in_(
                    [(uuid.UUID(identity), version) for identity, version in identities.items()]
                )
            )
        )
    ).all()
    signatures = {
        str(row.question_id): row.signature if postgres else _candidate_signature(row.signature)
        for row in versions
    }
    payload = QuestionGroupVersion.snapshot_payload
    eligible = QuestionGroupVersion.group_id.in_(
        select(QuestionGroupQuestion.group_id).where(
            QuestionGroupQuestion.question_id.in_([q.id for q in questions])
        )
    )
    if postgres:
        members = func.jsonb_array_elements(cast(payload["questions"], JSONB)).table_valued(
            column("value", JSONB)
        )
        projection = func.jsonb_build_object(
            "id",
            members.c.value["id"],
            "version",
            members.c.value["version"],
            "signature",
            _sql_candidate_signature(members.c.value["snapshot"]),
        )
        identities_json = (
            select(func.jsonb_agg(projection))
            .select_from(members)
            .correlate(QuestionGroupVersion)
            .scalar_subquery()
        )
    else:
        members = func.json_each(payload["questions"]).table_valued("value")
        projection = func.json_object(
            "id",
            func.json_extract(members.c.value, "$.id"),
            "version",
            func.json_extract(members.c.value, "$.version"),
            "snapshot",
            func.json_extract(members.c.value, "$.snapshot"),
        )
        identities_json = (
            select(func.json_group_array(projection))
            .select_from(members)
            .correlate(QuestionGroupVersion)
            .scalar_subquery()
        )
    records = (
        await db.execute(
            select(
                QuestionGroupVersion.id,
                payload["id"].as_string().label("group_id"),
                payload["assembly_policy"].as_string().label("policy"),
                identities_json.label("members"),
            )
            .where(eligible)
            .order_by(QuestionGroupVersion.created_at, QuestionGroupVersion.id)
        )
    ).all()
    result = {}
    for record in records:
        members = (
            json.loads(record.members) if isinstance(record.members, str) else record.members or []
        )
        bundle = {
            "id": record.group_id,
            "assembly_policy": record.policy,
            "questions": [],
            "_version_id": record.id,
        }
        matched = []
        for member in members:
            identity = member["id"]
            signature = (
                member.get("signature")
                if postgres
                else _candidate_signature(member.get("snapshot"))
            )
            compatible = identity in identities and (
                identities[identity] == member["version"]
                or bool(signature and signature == signatures.get(identity))
            )
            bundle["questions"].append(
                {
                    "id": identity,
                    "version": identities[identity] if compatible else member["version"],
                }
            )
            if compatible:
                matched.append(identity)
        for identity in matched:
            result.setdefault(identity, bundle)
    if selection_only or not result:
        return result
    full = (
        await db.scalars(
            select(QuestionGroupVersion).where(
                QuestionGroupVersion.id.in_({bundle["_version_id"] for bundle in result.values()})
            )
        )
    ).all()
    bundles = {row.id: copy.deepcopy(row.snapshot_payload) for row in full}
    return {identity: bundles[bundle["_version_id"]] for identity, bundle in result.items()}


def candidate_document(snapshot, label=None):
    public = student_stimulus(snapshot)
    public["display_label"] = label
    if snapshot.get("content_blocks"):
        public["title"] = ""
    # Images in older imports have no GFM presentation. Keep typed candidate
    # assets instead of flattening them to the importer's [Image] placeholder.
    public["images"] = (
        [
            {
                "asset": block["asset"],
                "alt": (
                    block.get("alternative_text", "Illustration du document")
                    if block.get("alternative_text_policy") != "REVIEW_ONLY"
                    else "Illustration du document"
                ),
                "caption": block.get("caption"),
            }
            for block in snapshot.get("content_blocks") or []
            if block.get("audience") == "CANDIDATE" and block.get("type") == "image"
        ]
        if not public["student_presentation"]
        else []
    )
    return public


def question_context(question, bundle=None, snapshot=None):
    """Explicit public projection; bank payloads and answer keys stay private."""
    data = QuestionStudentResponse.model_validate(question).model_dump(mode="json")
    bank = (
        snapshot.get("bank_payload")
        if snapshot is not None
        else getattr(question, "bank_payload", None)
    ) or {}
    scoring = (
        snapshot.get("scoring_payload")
        if snapshot is not None
        else getattr(question, "scoring_payload", None)
    ) or {}
    option_images = candidate_option_images(data["options"], bank, scoring)
    for option in data["options"]:
        if image := option_images.get(option["id"]):
            option["image"] = image
    data["question_set_id"] = gap_question_set(bank, bundle)
    if data["question_set_id"]:
        gap_id = (bank.get("targets") or [{}])[0].get("gap_id", "")
        marker = re.fullmatch(r"G(\d+)", gap_id)
        if marker:
            data["instructions"] = f"Complétez l’emplacement ({marker.group(1)})." + (
                f" {data['instructions']}" if data.get("instructions") else ""
            )

    sources = bundle.get("stimuli", []) if bundle else []
    if data["question_set_id"]:
        references = {(t["stimulus"]["id"], t["stimulus"]["revision"]) for t in bank["targets"]}
        sources = [
            member
            for member in sources
            if (member["id"], member["version"]) in references
            or (member["snapshot"].get("external_id"), member["snapshot"].get("source_revision"))
            in references
        ]
    data["document_group_id"] = str(bundle["id"]) if bundle else None
    data["group_instruction"] = bundle.get("instruction") if bundle else None
    data["documents"] = [
        candidate_document(member["snapshot"], member.get("display_label")) for member in sources
    ]
    if not sources:
        stimulus = (snapshot or {}).get("stimulus")
        if stimulus is None and getattr(question, "stimulus", None):
            from app.modules.admin.bank_service import stimulus_snapshot

            stimulus = (
                question.stimulus.model_dump(mode="json")
                if hasattr(question.stimulus, "model_dump")
                else stimulus_snapshot(question.stimulus)
            )
        if stimulus:
            data["documents"] = [candidate_document(stimulus)]
    # Legacy option blocks without an option-ID mapping remain visible as documents.
    local_sources = [("prompt", "Illustration de la question", bank.get("prompt", []))]
    option_ids = (scoring.get("portable_bank_v2") or {}).get("option_ids", {})
    inline_ids = {option_ids[option_id] for option_id in option_images if option_id in option_ids}
    local_sources.extend(
        (f"option:{index}", option.get("source_label") or chr(65 + index), option.get("blocks", []))
        for index, option in enumerate(bank.get("options", []))
        if option.get("option_id") not in inline_ids
    )
    for identity, label, blocks in local_sources:
        images = [
            b for b in blocks if b.get("type") == "image" and b.get("audience") == "CANDIDATE"
        ]
        if images:
            data["documents"].append(
                candidate_document(
                    {
                        "id": str(uuid.uuid5(uuid.UUID(str(data["id"])), identity)),
                        "modality": "reading",
                        "content_text": public_text(blocks),
                        "content_blocks": images,
                    },
                    label,
                )
            )
    return QuestionStudentResponse.model_validate(copy.deepcopy(data))


def gap_question_set(bank, bundle=None):
    """Only explicit gap targets identify one exercise with several answer slots.

    Sharing a passage or authoring group does not imply a shared interaction.
    Never infer a cloze exercise from question wording or document identity alone.
    """
    targets = bank.get("targets") or []
    if not targets or any(target.get("kind") != "GAP" for target in targets):
        return None
    references = {(target["stimulus"]["id"], target["stimulus"]["revision"]) for target in targets}
    if len(references) != 1:
        return None
    identity, revision = next(iter(references))
    scope = str(bundle["id"]) if bundle else "standalone"
    return f"gaps:{scope}:{identity}:{revision}"


def assembly_key(question, contexts):
    bundle = contexts.get(str(question.id))
    if bundle and bundle.get("assembly_policy") == "KEEP_TOGETHER":
        return ("group", bundle["id"])
    gap_set = gap_question_set(question.bank_payload or {}, bundle)
    return ("gaps", gap_set) if gap_set else ("question", str(question.id))
