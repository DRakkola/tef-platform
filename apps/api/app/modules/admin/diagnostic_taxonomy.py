"""Build the reviewable diagnostic release without modifying the active taxonomy."""

from __future__ import annotations

import copy
from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.modules.admin.taxonomy_seeder import TaxonomySeeder, TaxonomySeedValidator

VERSION = "v2-diagnostic"
VERSION_ID = "f8f352b8-f56f-4ed3-bf7d-e74c2fb8a8b1"
WEIGHTING_MODEL = "question_diagnostic_v1"


class DiagnosticTagContext(BaseModel):
    model_config = ConfigDict(extra="forbid")
    weighting_model: str = Field(pattern="^question_diagnostic_v1$")
    evidence_type: str = Field(pattern="^(DIRECT|SUPPORTING)$")
    rationale: str = Field(min_length=12, max_length=2000)
    evidence_quote: str | None = Field(default=None, max_length=2000)
    basis: str = Field(default="EDITORIAL_PROPOSAL", pattern="^(EDITORIAL_PROPOSAL|REVIEWED)$")
    confirmation_method: Literal["MANUAL", "USER_BULK"] | None = None

    @model_validator(mode="after")
    def meaningful_rationale(self):
        if len(self.rationale.strip()) < 12:
            raise ValueError("Explain what observable operation this question measures")
        return self


@lru_cache(maxsize=1)
def _cached_catalog() -> dict:
    data = copy.deepcopy(TaxonomySeeder.load_yaml())
    definitions = yaml.safe_load(
        (Path(__file__).parent / "seed/diagnostic_micro_skills.yaml").read_text(encoding="utf-8")
    )
    data["version"] = VERSION
    data["taxonomy_version"] = {
        "id": VERSION_ID,
        "version": VERSION,
        "name": "TEF Diagnostic Micro-skills V2",
        "status": "draft",
        "description": "Référentiel pédagogique de la plateforme : domaines, familles et cibles entraînables. Propositions éditoriales, sans équivalence automatique avec un niveau officiel.",
    }
    data["modalities"] = [m for m in data["modalities"] if m["code"] != "lexique_structure"]
    data["task_types"] = [t for t in data["task_types"] if t["modality"] != "lexique_structure"]
    tasks = {t["code"] for t in data["task_types"]}
    data["task_type_skills"] = {k: v for k, v in data["task_type_skills"].items() if k in tasks}
    leaves = []
    for parent in data["skills"]:
        parent["applicable_modalities"] = [
            m for m in parent.get("applicable_modalities", []) if m != "lexique_structure"
        ]
        if not parent.get("assessable", True):
            continue
        children = definitions.get(parent["code"])
        if not children:
            raise ValueError(f"Missing granular targets for {parent['code']}")
        parent["assessable"] = False
        for order, (suffix, can_do) in enumerate(children.items()):
            leaves.append(
                {
                    "code": f"{parent['code']}.{suffix}",
                    "name": can_do,
                    "dimension": parent["dimension"],
                    "domain": parent["domain"],
                    "description": can_do
                    + ". Associer uniquement si la résolution de cet item exige cette opération.",
                    "parent_code": parent["code"],
                    "assessable": True,
                    "order_index": parent.get("order_index", 0) * 100 + order,
                    "applicable_modalities": list(parent["applicable_modalities"]),
                    "diagnostic_profile": {
                        "can_do": can_do,
                        "tag_when": "Le contraste entre les réponses nécessite cette opération et peut être justifié par un indice du document ou de l'énoncé.",
                        "do_not_tag_when": "La forme est seulement présente dans le document, sans être nécessaire pour départager les réponses.",
                        "practice_focus": can_do,
                        "evidence_basis": "EDITORIAL_PROPOSAL",
                    },
                }
            )
    oral_root = next(s for s in data["skills"] if s["code"] == "oral_mechanics")
    oral_root["name"] = "Traitement de la chaîne orale"
    oral_root["applicable_modalities"] = ["listening", "speaking"]
    # Receptive audio decoding is distinct from productive pronunciation.
    data["skills"].append(
        {
            "code": "auditory_decoding",
            "name": "Décodage de la chaîne orale",
            "dimension": "language",
            "domain": "phonology",
            "description": "Décoder les formes sonores utiles à la compréhension.",
            "parent_code": "oral_mechanics",
            "assessable": False,
            "applicable_modalities": ["listening"],
        }
    )
    for suffix, name in {
        "word_segmentation": "Identifier les mots dans une chaîne orale continue",
        "numbers_dates": "Discriminer les nombres, dates et horaires à l'oral",
        "reduced_forms": "Reconnaître des formes réduites et des enchaînements fréquents",
    }.items():
        leaves.append(
            {
                "code": f"auditory_decoding.{suffix}",
                "name": name,
                "dimension": "language",
                "domain": "phonology",
                "description": name,
                "parent_code": "auditory_decoding",
                "assessable": True,
                "applicable_modalities": ["listening"],
                "diagnostic_profile": {
                    "can_do": name,
                    "practice_focus": name,
                    "tag_when": "Une opposition sonore est nécessaire pour résoudre l'item.",
                    "do_not_tag_when": "L'item ne permet pas de distinguer un décodage sonore d'une difficulté de sens.",
                    "evidence_basis": "EDITORIAL_PROPOSAL",
                },
            }
        )
    data["skills"].extend(leaves)
    data["task_type_skills"] = {
        t["code"]: [
            s["code"] for s in data["skills"] if t["modality"] in s.get("applicable_modalities", [])
        ]
        for t in data["task_types"]
    }
    # Crosswalks are broad-to-narrow candidate sets, never transfers of historical mastery.
    data["diagnostic_policy"] = {
        "weighting_model": WEIGHTING_MODEL,
        "weight_sum": 1,
        "max_tags": 5,
        "taggable_nodes": "ASSESSABLE_LEAVES_ONLY",
        "one_primary": True,
        "weight_basis": "EDITORIAL_PRIOR_NOT_EMPIRICAL_CALIBRATION",
        "historical_mastery_transfer": "NONE",
        "official_score_equivalence": False,
        "min_distinct_documents_for_diagnosis": 3,
        "wrong_answer_attribution": "ASSOCIATION_NOT_CAUSAL_PROOF",
    }
    data["legacy_crosswalk"] = {
        parent: [f"{parent}.{suffix}" for suffix in children]
        for parent, children in definitions.items()
    }
    TaxonomySeedValidator.validate_dataset(data)
    return data


def build_diagnostic_catalog() -> dict:
    return copy.deepcopy(_cached_catalog())


def diagnostic_profile(code: str) -> dict | None:
    return next(
        (s.get("diagnostic_profile") for s in _cached_catalog()["skills"] if s["code"] == code),
        None,
    )


def render_catalog_markdown(catalog: dict) -> str:
    children: dict[str | None, list[dict]] = {}
    for skill in catalog["skills"]:
        children.setdefault(skill.get("parent_code"), []).append(skill)
    lines = [
        "# Diagnostic micro-skill catalog V2",
        "",
        "Status: draft for editorial review. Platform-authored teaching targets.",
        "",
        "Tag assessable leaves; question weights total 100% across all targets.",
        "",
    ]

    def render(skill, depth):
        if skill["assessable"]:
            lines.append(
                f"- `{skill['code']}` — {skill['name']} ({', '.join(skill['applicable_modalities'])})"
            )
        else:
            lines.extend(["", "#" * depth + " " + skill["name"], ""])
            for child in sorted(
                children.get(skill["code"], []), key=lambda item: item.get("order_index", 0)
            ):
                render(child, depth + 1)

    for root in sorted(children.get(None, []), key=lambda item: item.get("order_index", 0)):
        render(root, 2)
    return "\n".join(lines) + "\n"
