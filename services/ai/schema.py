import re

ALLOWED_CORRECTION_CATEGORIES = {
    "grammar",
    "sentence_structure",
    "vocabulary",
    "phrasing",
    "clarity",
}


def _strings(value, limit=20, length_limit=2000):
    if not isinstance(value, list):
        return None
    if len(value) > limit:
        return None
    if any(
        not isinstance(item, str) or not item.strip() or len(item) > length_limit for item in value
    ):
        return None
    return value


def contains_markup_or_script(value: str) -> bool:
    return bool(re.search(r"<\s*/?\s*(script|style|iframe|object|embed)\b|<[^>]+>", value, re.I))


def validate_analysis_feedback(data: dict, transcript: str | None = None) -> dict:
    if not isinstance(data, dict):
        raise ValueError("Analysis must be an object")
    required = (
        "strengths",
        "corrections",
        "vocabulary",
        "clarity",
        "relevance",
        "completeness",
        "better_answer",
        "next_task",
        "limitations",
    )
    if any(key not in data for key in required):
        raise ValueError("Analysis is missing required fields")

    for key in ("strengths", "vocabulary", "clarity", "relevance", "completeness", "limitations"):
        if _strings(data[key]) is None:
            raise ValueError(f"Invalid {key}")

    corrections = data["corrections"]
    if not isinstance(corrections, list) or len(corrections) > 20:
        raise ValueError("Invalid corrections")
    clean_corrections = []
    for correction in corrections:
        if not isinstance(correction, dict):
            raise ValueError("Invalid correction")
        if set(correction) - {"category", "original", "fix", "explanation"}:
            raise ValueError("Unknown correction field")
        if any(
            not isinstance(correction.get(key), str)
            or not correction[key].strip()
            or len(correction[key]) > 2000
            for key in ("category", "original", "fix", "explanation")
        ):
            raise ValueError("Invalid correction text")
        if correction["category"] not in ALLOWED_CORRECTION_CATEGORIES:
            raise ValueError("Unknown correction category")
        if any(
            contains_markup_or_script(correction[key]) for key in ("original", "fix", "explanation")
        ):
            raise ValueError("Markup is not allowed")
        if transcript is not None and correction["original"] not in transcript:
            raise ValueError("Correction does not match the submitted answer")
        clean_corrections.append(correction)

    for key in ("better_answer", "next_task"):
        value = data[key]
        if not isinstance(value, str) or not value.strip() or len(value) > 5000:
            raise ValueError(f"Invalid {key}")
        if contains_markup_or_script(value):
            raise ValueError("Markup is not allowed")

    for key in (
        "strengths",
        "vocabulary",
        "clarity",
        "relevance",
        "completeness",
        "limitations",
    ):
        if any(contains_markup_or_script(item) for item in data[key]):
            raise ValueError("Markup is not allowed")

    cleaned = {key: data[key] for key in required}
    cleaned["corrections"] = clean_corrections
    return cleaned
