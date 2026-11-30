import re

FILLER_WORDS = {"um", "uh", "erm", "ah"}


def count_words(text: str) -> int:
    return len(re.findall(r"\b[\w'-]+\b", text, re.UNICODE))


def compute_measured_metrics(transcript: str, segments: list[dict]) -> dict:
    words = re.findall(r"\b[\w'-]+\b", transcript.lower(), re.UNICODE)
    duration = max((float(segment.get("end", 0)) for segment in segments), default=0.0)
    filler_count = sum(word.strip("'") in FILLER_WORDS for word in words)
    wpm = round((count_words(transcript) / duration) * 60, 1) if duration > 0 else 0.0
    pause_count = 0
    previous_end = None
    for segment in sorted(segments, key=lambda item: float(item.get("start", 0))):
        start = float(segment.get("start", 0))
        if previous_end is not None and start - previous_end >= 1.0:
            pause_count += 1
        previous_end = float(segment.get("end", start))
    return {
        "duration_seconds": round(duration, 2),
        "words_per_minute": wpm,
        "filler_words": filler_count,
        "pause_count": pause_count,
        "word_count": count_words(transcript),
    }
