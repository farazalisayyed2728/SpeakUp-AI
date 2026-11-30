def merge_segments(segments: list[dict]) -> tuple[str, list[dict]]:
    ordered = sorted(
        (segment for segment in segments if isinstance(segment, dict)),
        key=lambda segment: float(segment.get("start", 0)),
    )
    merged = " ".join(str(segment.get("text", "")).strip() for segment in ordered).strip()
    return merged, ordered
