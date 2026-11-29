import json
import subprocess


def inspect_audio(path: str) -> dict:
    try:
        result = subprocess.run(  # noqa: S603
            [
                "/usr/bin/ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration,format_name:stream=codec_name",
                "-of",
                "json",
                path,
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=30,
        )
        data = json.loads(result.stdout)
    except (subprocess.SubprocessError, json.JSONDecodeError, FileNotFoundError) as exc:
        raise ValueError("The uploaded file could not be decoded as audio.") from exc

    streams = data.get("streams") or []
    if not streams or not any(stream.get("codec_name") for stream in streams):
        raise ValueError("The uploaded file contains no decodable audio.")
    duration = float(data.get("format", {}).get("duration") or 0)
    if duration <= 0:
        raise ValueError("The uploaded audio has no measurable duration.")
    return {
        "duration_seconds": round(duration),
        "detected_type": data.get("format", {}).get("format_name", "unknown"),
        "codec": streams[0].get("codec_name", "unknown"),
    }
