"""Project candidate-visible image choices from a working or frozen question."""

from app.modules.assessments.bank_schemas import CandidateImage


def candidate_option_images(options, bank, scoring):
    portable = (scoring.get("portable_bank_v2") or {}).get("option_ids", {})
    source_options = {
        option["option_id"]: option for option in bank.get("options", []) if option.get("option_id")
    }
    recorded = scoring.get("option_image_blocks") or {}
    result = {}
    for option in options:
        option_id = str(option["id"])
        source = source_options.get(portable.get(option_id), {})
        blocks = [
            block
            for block in source.get("blocks", [])
            if block.get("type") == "image" and block.get("audience") == "CANDIDATE"
        ]
        if len(blocks) > 1:
            continue
        block = blocks[0] if blocks else recorded.get(option_id)
        if not block or block.get("type") != "image" or block.get("audience") != "CANDIDATE":
            continue
        alt = (
            block.get("alternative_text")
            if block.get("alternative_text_policy") != "REVIEW_ONLY"
            else None
        )
        result[option_id] = CandidateImage(
            asset=block["asset"], alt=alt or "Illustration du choix", caption=block.get("caption")
        )
    return result
