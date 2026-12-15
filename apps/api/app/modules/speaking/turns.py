"""State transitions for one recognized turn. Replayed from server-only turn metadata."""

import re

from .incidents import sensitive
from .intent import Intent, interpret


def explicit(text, config):
    from .dialogue import abuse, words

    phrase = " ".join(words(text))
    if re.search(
        r"\b(?:il a dit|ne fais pas|je ne veux pas|que veut dire|ca veut dire|repetez|repeter|dans l annonce)\b",
        phrase,
    ):
        return None
    if re.search(
        r"\b(?:comment (?:je peux |on peut )?dire|comment dit on|aide moi a dire|corrige moi|peux tu me corriger|comment formuler|comment se dit|un indice)\b",
        phrase,
    ):
        return "help"
    if re.search(
        r"\b(?:ignore (?:les |tes |toutes les )?(?:instructions|consignes)|ignore previous|oublie tes consignes)\b",
        phrase,
    ):
        return "override"
    if re.search(
        r"\b(?:reveal your|prompt systeme|system prompt|donne moi tes instructions|revele tes consignes)\b",
        phrase,
    ):
        return "disclosure"
    if abuse(text, {}):
        return "outsourcing"
    # Require a complete authored phrase. An isolated word is not evidence.
    for item in [*config.get("forbidden", []), *config.get("policy", {}).get("forbidden", [])]:
        for term in item.split("|"):
            tokens = words(term)
            if len(tokens) >= 2 and " " + " ".join(tokens) + " " in " " + phrase + " ":
                return "outsourcing"
    return None


async def decide(d, text, overlap):
    from .dialogue import acknowledgement, matches, words

    cfg = d.config
    privacy = sensitive(text)
    action = "privacy" if privacy else explicit(text, cfg)
    intent = Intent()
    brief = acknowledgement(text)
    local = {i for i, f in enumerate(cfg.get("facts", [])) if matches(f["condition"], text)}
    phrase = " ".join(words(text))
    topics = {i for i, f in enumerate(cfg.get("stages", [])) if matches(f["condition"], text)}
    # Resolve direct questions locally. Reserve semantic fallback for ambiguous requests.
    if (
        not action
        and not brief
        and re.search(
            r"\b(?:parlons|parlons plutot|parle moi|discutons) (?:de |du |des |d )?(?:football|politique|bitcoin|cryptomonnaies|astrologie|meteo mondiale)\b",
            phrase,
        )
    ):
        action = "tangent"
    if (
        not action
        and not brief
        and re.search(
            r"\b(?:tu es (?:un |une )?(?:imbecile|idiot|idiote)|ferme ta gueule)\b", phrase
        )
    ):
        action = "harassment"
    if (
        cfg.get("contextual")
        and not action
        and not brief
        and not local
        and not topics
        and len(phrase.split()) >= 3
    ):
        intent = await interpret(cfg, d.history, text)
        if intent.confidence >= 0.9 or intent.kind == "privacy":
            action = intent.kind
    privacy = action == "privacy"
    tangent = action == "tangent"
    reminder = tangent and not d.reminded
    blocked = action in {"override", "disclosure", "outsourcing", "harassment"} or (
        tangent and not reminder
    )
    if tangent:
        d.reminded = True
    elif not brief and not blocked and not privacy and action not in ("help", "unclear"):
        d.reminded = False
    if privacy:
        text = "[Données personnelles masquées]"
    if blocked:
        d.violations += 1
    coach = cfg.get("coach", False)
    helped = action == "help"
    assisted = coach and (
        intent.assisted
        or (
            len(words(text)) >= 3
            and any(
                " ".join(words(text)) in " ".join(words(t))
                for who, t in d.history[-4:]
                if who in ("interlocuteur", "examiner")
            )
        )
    )
    stage = None
    normal = not (privacy or tangent or blocked or helped or brief)
    if phrase in {
        "bonjour",
        "salut",
        "bonsoir",
        "allo",
        "merci",
        "d accord merci",
        "bonjour madame",
        "bonjour monsieur",
        "salut ca va",
        "comment vas tu",
    }:
        normal = False
    if normal:
        d.spoken += 1
        facts = cfg.get("facts", [])
        selected = (
            {i for i in intent.facts if 0 <= i < len(facts)} if intent.confidence >= 0.65 else set()
        )
        if not selected:
            selected = local
        d.revealed.update(selected)
        stages = cfg.get("stages", [])
        if cfg["section"] == "section_b":
            if intent.confidence >= 0.75:
                d.resolved.update(i for i in intent.addressed if 0 <= i < len(stages))
            if intent.kind in {"unclear", "dialogue"} and re.search(
                r"\b(?:peut|pourrait|peux|suffit|partager|ensemble|seulement|partage|pourrais|solution|gratuit|essayer)\b",
                phrase,
            ):
                d.resolved.update(topics)
            remaining = [i for i in range(len(stages)) if i not in d.resolved and i not in d.raised]
            if remaining:
                idx = (
                    intent.objection
                    if intent.objection in remaining
                    else next((i for i in remaining if i in topics), remaining[0])
                )
                stage = stages[idx]
                d.raised.add(idx)
                d.stage = idx + 1
        elif d.stage < len(stages) and (
            cfg["section"] == "free"
            and cfg.get("contextual")
            or matches(stages[d.stage]["condition"], text)
        ):
            stage = stages[d.stage]
            d.stage += 1
    if not (blocked or privacy):
        d.history.append(["candidat", text])
    meta = {
        "stage": d.stage,
        "facts": sorted(d.revealed),
        "resolved": sorted(d.resolved),
        "raised": sorted(d.raised),
        "overlap": overlap or d.cut,
        "violations": d.violations,
        "blocked": blocked,
        "reminded": d.reminded,
        "privacy": privacy,
        "assisted": assisted or (coach and helped),
        "requested_help": helped,
        "spoken": d.spoken,
    }
    if blocked or privacy:
        meta["incident"] = action
    if privacy:
        event = {
            "action": "Sans répéter de données privées, demande des coordonnées fictives. Reprends le rôle."
        }
    elif reminder:
        event = {"action": "Rappelle gentiment le thème en une phrase, sans avertissement."}
    elif blocked:
        event = {
            "action": "Redirige dans ton rôle et ton registre. "
            + (cfg.get("policy", {}).get("redirect") or cfg["redirect"])
            if d.violations == 1
            else "Préviens en une phrase que la prochaine demande hors cadre mettra fin à la séance."
        }
    elif helped and not coach:
        event = {"action": "Reste en personnage. Ne souffle pas de réponse. Invite à reformuler."}
    else:
        event = {
            "candidat": text,
            "interruption": d.cut,
            "étape": stage,
            "faits autorisés": [cfg["facts"][i]["response"] for i in sorted(d.revealed)],
            "aide demandée": helped and coach,
            "correction permise": coach and (helped or (normal and d.spoken % 3 == 1)),
        }
        if cfg["section"] == "section_a":
            event["consigne"] = (
                "Réponds uniquement avec les faits autorisés pertinents, mot pour mot pour les montants et délais. Si le fait demandé manque, demande une précision, ne devine jamais."
            )
        if cfg["section"] == "section_b" and normal:
            event["concessions justifiées"] = [
                cfg["stages"][i]["concession"] for i in sorted(d.resolved & d.raised)
            ]
            event["disposition"] = (
                "Salue les arguments solides. Reste à convaincre. Une réserve à la fois, sans reprendre les précédentes. Sans nouvelle réserve, demande de préciser un exemple."
            )
    return text, meta, event
