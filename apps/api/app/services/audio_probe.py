"""Probe untrusted audio on the server (sections 8 and 9): trust nothing the browser says.

ffprobe runs with a time limit, a memory limit, no network protocols and an allowed list of formats.
"""

import json
import resource
import subprocess
from pathlib import Path

ALLOWED_FORMATS = "matroska,webm,ogg,mov,mp4,m4a,3gp,wav"
TIMEOUT_S = 15
MEMORY_BYTES = 512 * 1024 * 1024


def _limit() -> None:
    try:
        resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    except (ValueError, OSError):
        pass  # not enforced on every OS (macOS); the time limit still applies


def _run(args: list[str]) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-format_whitelist",
                               ALLOWED_FORMATS, *args], capture_output=True, text=True, timeout=TIMEOUT_S,
                              preexec_fn=_limit, check=False)
    except subprocess.TimeoutExpired:
        return None


def _length_from_packets(path: Path) -> float:
    """Browser WebM recordings carry no duration in the header: read where the last audio packet ends."""
    out = _run(["-select_streams", "a:0", "-show_entries", "packet=pts_time,duration_time", "-of", "csv=p=0",
                str(path)])
    end = float("nan")
    if out is None or out.returncode != 0:
        return end
    for line in out.stdout.splitlines():
        parts = line.strip().split(",")
        try:
            end = float(parts[0]) + (float(parts[1]) if len(parts) > 1 and parts[1] not in ("", "N/A") else 0.0)
        except ValueError:
            continue
    return end


def probe(path: Path) -> dict | None:
    """Returns {"format": ..., "duration_s": ...} for a single-audio-stream file, or None if it isn't one."""
    out = _run(["-show_entries", "format=format_name,duration:stream=codec_type", "-of", "json", str(path)])
    if out is None or out.returncode != 0:
        return None
    info = json.loads(out.stdout or "{}")
    streams = [s.get("codec_type") for s in info.get("streams", [])]
    if streams.count("audio") != 1 or "video" in streams:
        return None
    fmt = info.get("format", {})
    try:
        duration = float(fmt.get("duration", "nan"))
    except ValueError:
        duration = float("nan")
    if duration != duration:  # NaN: no duration in the header
        duration = _length_from_packets(path)
    return {"format": fmt.get("format_name", ""), "duration_s": duration}
