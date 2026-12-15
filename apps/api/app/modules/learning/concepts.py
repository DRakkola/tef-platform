"""Versioned teaching concepts shared by the blind evaluator and the learning worker."""

import datetime as dt
import re
from typing import Literal

from pydantic import BaseModel, Field

from app.modules.billing.learning_access import utc

VERSION = "profile-1"
AREAS = {
    "grammar": "Grammaire",
    "vocabulary": "Lexique",
    "interaction": "Interaction",
    "coherence": "Cohérence",
    "register": "Registre",
    "task": "Réalisation de la tâche",
    "pronunciation": "Prononciation",
    "fluency": "Fluidité",
    "inquiry": "Questions et relances",
    "persuasion": "Argumentation",
}
# Canonical code, parent competency, observable skill and transfer task.
CONCEPTS = {
    "si_imparfait": (
        "grammar",
        "Hypothèse avec si",
        "Imaginez deux situations irréelles avec si et proposez une solution.",
    ),
    "accord": ("grammar", "Accords", "Décrivez deux personnes en variant le genre et le nombre."),
    "temps_passe": (
        "grammar",
        "Temps du passé",
        "Racontez un souvenir en distinguant le décor des événements.",
    ),
    "preposition": (
        "grammar",
        "Prépositions",
        "Situez trois lieux et décrivez un trajet entre eux.",
    ),
    "pronoms": (
        "grammar",
        "Pronoms compléments",
        "Reprenez deux noms par des pronoms dans une réponse.",
    ),
    "precision": (
        "vocabulary",
        "Précision lexicale",
        "Remplacez trois mots vagues par des termes précis.",
    ),
    "connecteurs": (
        "coherence",
        "Connecteurs logiques",
        "Reliez une idée, sa cause et une conséquence.",
    ),
    "registre": (
        "register",
        "Registre adapté",
        "Reformulez la même demande pour un ami et une responsable.",
    ),
    "relance": (
        "inquiry",
        "Question de suivi",
        "Rebondissez sur une réponse avec deux demandes de précision.",
    ),
    "objection": (
        "persuasion",
        "Réponse à une objection",
        "Reconnaissez une réserve et proposez une solution concrète.",
    ),
    "ecoute": (
        "interaction",
        "Écoute active",
        "Reformulez le point de vue entendu avant de répondre.",
    ),
    "consigne": (
        "task",
        "Respect de la consigne",
        "Résumez la demande et vérifiez que chaque point est traité.",
    ),
    "rythme": ("fluency", "Groupes de souffle", "Marquez une pause entre deux idées complètes."),
    "liaison": (
        "pronunciation",
        "Liaisons audibles",
        "Comparez à voix haute « un ami » et « des amis ».",
    ),
    "sons": (
        "pronunciation",
        "Intelligibilité des sons",
        "Prononcez le mot corrigé dans trois phrases différentes.",
    ),
}


class Demonstration(BaseModel):
    concept: str = Field(max_length=48)
    evidence: int
    quote: str = Field(min_length=1, max_length=300)
    result: Literal["error", "success"]


def conditional(text):
    return bool(re.search(r"\bsi\s+j['’](?:aurais|aurai|serais)\b", text.casefold()))


def verified_signals(review, valid, corrections):
    """Require the exact candidate quote and a matching correction for every error."""
    signals = []
    for item in review.demonstrations:
        turn = valid.get(item.evidence)
        if (
            not turn
            or item.concept not in CONCEPTS
            or item.quote.casefold() not in turn["text"].casefold()
        ):
            continue
        if CONCEPTS[item.concept][0] in ("fluency", "pronunciation") and not turn.get(
            "audio_reviewed"
        ):
            continue
        matches = [
            c
            for c in corrections
            if c["evidence"] == item.evidence and c["quote"].casefold() == item.quote.casefold()
        ]
        if item.result == "success" and any(
            c["evidence"] == item.evidence
            and (
                c["quote"].casefold() in item.quote.casefold()
                or item.quote.casefold() in c["quote"].casefold()
            )
            for c in corrections
        ):
            continue
        if (item.result == "error") != bool(matches):
            continue
        signals.append(
            {**item.model_dump(), "correction": matches[0]["correction"] if matches else ""}
        )
    return signals


def lifecycle(rows):
    """Replay in performance order, including delayed grades. At most one proof per source and material."""
    errors = assisted = success = streak = 0
    state = None
    first = last = provisional = None
    seen = set()
    activities = set()
    transitions = []
    examples = {}
    contexts = set()
    challenge = {}

    def context(data):
        return (data.get("difficulty"), data.get("level"))

    def comparable_challenge(data):
        # A simpler prompt does not resolve a difficulty first seen on harder material.
        for index, value in enumerate(context(data)):
            original = challenge.get(index)
            if original is None or value == original:
                continue
            if isinstance(value, int) and isinstance(original, int) and value >= original:
                continue
            scales = [("lenient", "standard", "challenging"), ("A1", "A2", "B1", "B2", "C1", "C2")]
            if not any(
                value in scale and original in scale and scale.index(value) >= scale.index(original)
                for scale in scales
            ):
                return False
        return True

    failed = {
        r.data["activity"] for r in rows if r.data["independent"] and r.data["outcome"] == "error"
    }
    for event in rows:
        data = event.data
        at = utc(event.observed_at)
        activity = data["activity"]
        material = data["material"]
        before = state
        if data["outcome"] == "assisted":
            assisted += 1
            if state in ("detected", "recurring"):
                state = "practicing"
        elif not data["independent"] or activity in activities:
            continue
        elif data["outcome"] == "error":
            if comparable_challenge(data):
                challenge = dict(enumerate(context(data)))
            errors += 1
            first = first or at
            last = at
            examples = {k: data.get(k, "") for k in ("quote", "correction")}
            state = (
                "reopened"
                if state in ("retained", "provisional")
                else "recurring"
                if errors >= 2
                else "detected"
            )
            streak = 0
            contexts.clear()
            provisional = None
        elif (
            state and material not in seen and activity not in failed and comparable_challenge(data)
        ):
            success += 1
            streak += 1
            contexts.add(data.get("context") or material)
            if provisional and at >= provisional + dt.timedelta(days=14):
                state = "retained"
            elif streak >= 3 and len(contexts) >= 2:
                provisional = provisional or at
                state = "provisional"
            elif streak >= 2:
                state = "improving"
            else:
                state = "practicing"
        else:
            if data["independent"]:
                seen.add(material)
            continue
        if data["independent"]:
            activities.add(activity)
            seen.add(material)
        if not state:
            continue
        if state != before:
            transitions.append(
                {"state": state, "at": at.isoformat(), "source": str(event.source_id)}
            )
        days = (
            30
            if state == "retained"
            else 14
            if state == "provisional"
            else 7
            if streak >= 2
            else 3
            if streak
            else 1
        )
        due = (provisional if state == "provisional" else at) + dt.timedelta(days=days)
        trigger = event.id
    if not state:
        return None
    return (
        state,
        due,
        dict(
            **examples,
            first=first.isoformat(),
            last=last.isoformat(),
            errors=errors,
            successes=success,
            assisted=assisted,
            transitions=transitions,
            trigger=str(trigger),
            interval=days,
        ),
    )
