def compute_duration(segments: list[dict]) -> float:
    return max((float(segment.get("end", 0)) for segment in segments), default=0.0)
