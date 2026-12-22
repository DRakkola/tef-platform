"""Editorial sections for the reading and listening question bank."""

from typing import Any, Literal

TefSection = Literal["CE1", "CE2", "CE3", "CE4", "CE5", "CO1", "CO2", "CO3", "CO4"]

TASK_SECTIONS: dict[str, TefSection] = {
    "daily_document": "CE1",
    "sentence_gap": "CE2",
    "text_gap": "CE2",
    "document_matching": "CE3",
    "graph_matching": "CE3",
    "administrative_document": "CE4",
    "professional_document": "CE4",
    "press_article": "CE5",
    "short_announcement": "CO2",
    "public_survey": "CO2",
    "radio_broadcast": "CO3",
    "conversation_extract": "CO4",
    "message_association": "CO4",
    "phonological_recognition": "CO4",
}


def infer_tef_section(task_code: str | None, bank: dict[str, Any] | None) -> TefSection | None:
    # In the original eight-section CO bank the analytical recordings share
    # the radio task type. Their editorial heading distinguishes them.
    if bank:
        source = bank.get("source_metadata")
        if (
            isinstance(source, dict)
            and source.get("section_title") == "Documents oraux analytiques"
        ):
            return "CO4"
        if bank.get("format_code") == "CO_AUDIO_IMAGE_MC4":
            return "CO1"
    return TASK_SECTIONS.get(task_code or "")
