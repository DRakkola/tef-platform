"""Offline, fingerprinted enrichment proposals. Never writes taxonomy or bank records."""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from typing import Any

from app.modules.admin.diagnostic_taxonomy import WEIGHTING_MODEL, build_diagnostic_catalog
from app.modules.admin.reading_diagnostic_mapping import QUALITY_FLAGS, proposed_targets


def fingerprint(value) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def block_text(blocks):
    parts = []
    for block in blocks:
        if block.get("audience") != "CANDIDATE":
            continue
        for run in block.get("runs", []):
            parts.append(run.get("text", "___"))
    return " ".join(parts)


def build_question_proposal(q: dict, stimuli: dict) -> dict:
    """Build one pending proposal from its immutable source and explicit editorial map."""
    skills = {s["code"]: s for s in build_diagnostic_catalog()["skills"]}
    codes = proposed_targets()[q["id"]]
    tags: list[dict[str, Any]] = []
    source_views = []
    for target in q["targets"]:
        ref = target["stimulus"]
        stimulus = stimuli[(ref["id"], ref["revision"])]
        view = stimulus.get("student_presentation")
        source_views.append(view["markdown"] if view else block_text(stimulus["blocks"]))
    cluster = fingerprint(sorted(set(source_views))) if source_views else q["id"]
    option_views = [
        {
            "id": o["option_id"],
            "text": block_text(o["blocks"]) or o.get("source_label") or "[Illustration]",
            "stimulus_target": o.get("stimulus_target"),
        }
        for o in q["options"]
    ]
    contrast = (
        " / ".join(o["text"] for o in option_views)[:700]
        if not any(o["stimulus_target"] for o in option_views)
        else None
    )
    source_reason = q["feedback"].get("explanation")
    for i, (code, weight) in enumerate(codes):
        skill = skills.get(code)
        if not skill or not skill["assessable"] or "reading" not in skill["applicable_modalities"]:
            raise ValueError(f"Not an assessable reading target: {code}")
        tags.append(
            {
                "skill_code": code,
                "role": "primary" if i == 0 else "secondary",
                "weight": weight,
                "context": {
                    "weighting_model": WEIGHTING_MODEL,
                    "evidence_type": "DIRECT" if i == 0 else "SUPPORTING",
                    "rationale": ("Cible principale : " if i == 0 else "Appui à vérifier : ")
                    + skill["description"]
                    + (
                        " Justification fournie par la source, à vérifier : " + source_reason[:850]
                        if source_reason
                        else ""
                    ),
                    "evidence_quote": contrast,
                    "basis": "EDITORIAL_PROPOSAL",
                },
            }
        )
    if abs(sum(t["weight"] for t in tags) - 1) > 0.001:
        raise ValueError("Each question's proposed weights must sum to one")
    suffix = q["id"].split(":Q:", 1)[1]
    flags = list(QUALITY_FLAGS.get(suffix, []))
    if not q.get("answer_key"):
        flags.append("ANSWER_KEY_MISSING")
    if suffix in ("E:003", "E:009", "E:012"):
        flags.append("ILLUSTRATIVE_TREND: do not diagnose numerical precision from invented values")
    return {
        "document_cluster": cluster,
        "question_external_id": q["id"],
        "source_revision": q["revision"],
        "source_record_sha256": fingerprint(q),
        "review_status": "PENDING",
        "ready_for_apply": False,
        "flags": flags,
        "legacy_skill_tags": q["metadata"]["skill_tags"],
        "proposed_tags": tags,
        "stimulus_targets": q["targets"],
        "candidate_prompt": block_text(q["prompt"]),
        "candidate_document_excerpt": "\n\n".join(source_views)[:1600],
        "options": option_views,
        "source_feedback": q["feedback"].get("explanation"),
        "review_instructions": "Vérifier la cible contre le contraste entre réponses, citer l'indice nécessaire et ajuster les poids. Aucun transfert automatique de maîtrise historique.",
    }


def build_reading_proposal(bank: dict) -> dict:
    catalog = build_diagnostic_catalog()
    skills = {s["code"]: s for s in catalog["skills"]}
    mapping = proposed_targets()
    questions = {q["id"]: q for q in bank["questions"]}
    if set(questions) != set(mapping):
        raise ValueError(
            "This editorial mapping applies only to the supplied 214-question bank. Do not infer tags for unmatched items."
        )
    if len(questions) != len(bank["questions"]):
        raise ValueError("Question IDs must be unique")
    stimuli = {(s["id"], s["revision"]): s for s in bank["stimuli"]}

    coverage = defaultdict(set)
    items = []
    for q in bank["questions"]:
        item = build_question_proposal(q, stimuli)
        for tag in item["proposed_tags"]:
            coverage[tag["skill_code"]].add(item["document_cluster"])
        items.append(item)
    leaf_codes = {
        s["code"]
        for s in skills.values()
        if s["assessable"] and "reading" in s["applicable_modalities"]
    }
    return {
        "schema_version": "tef.diagnostic-tagging-proposal.v1",
        "target_taxonomy": catalog["taxonomy_version"],
        "weighting_model": WEIGHTING_MODEL,
        "source_export_id": bank["export_id"],
        "source_bank_sha256": fingerprint(bank),
        "status": "DRAFT_REQUIRES_EDITORIAL_REVIEW",
        "database_writes": 0,
        "summary": {
            "questions": len(items),
            "proposed_tags": sum(len(i["proposed_tags"]) for i in items),
            "tag_count_distribution": dict(Counter(len(i["proposed_tags"]) for i in items)),
            "targeted_micro_skills": len(coverage),
            "flags_requiring_review": sum(bool(i["flags"]) for i in items),
            "reading_micro_skills_below_three_distinct_documents": sum(
                len(coverage[c]) < 3 for c in leaf_codes
            ),
        },
        "coverage": [
            {
                "skill_code": c,
                "distinct_document_count": len(coverage[c]),
                "status": "COVERAGE_CANDIDATE"
                if len(coverage[c]) >= 3
                else "MORE_INDEPENDENT_ITEMS_REQUIRED",
            }
            for c in sorted(leaf_codes)
        ],
        "questions": items,
    }
