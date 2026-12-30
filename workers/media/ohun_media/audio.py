"""Audio checks for voice samples (section 8). Pure functions on float32 mono arrays, plus a safe decoder."""

import re
import resource
import subprocess
from pathlib import Path

import numpy as np

ALLOWED_FORMATS = "matroska,webm,ogg,mov,mp4,m4a,3gp,wav"
DECODE_TIMEOUT_S = 60
MEMORY_BYTES = 1024 * 1024 * 1024

# Section 8 numbers, "tune these in phase 0".
MIN_SECONDS, MAX_SECONDS = 8.0, 25.0
MIN_SNR_DB = 15.0
CLIP_LEVEL, MAX_CLIPPED_SHARE = 0.999, 0.001
MAX_SAMPLE_WER = 0.25


def _limit() -> None:
    try:
        resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    except (ValueError, OSError):
        pass


def decode(path: Path, rate: int) -> np.ndarray:
    """Untrusted file -> mono float32 at `rate`. No network protocols, allowed formats only, time and memory limits."""
    out = subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-protocol_whitelist", "file,pipe", "-format_whitelist", ALLOWED_FORMATS,
         "-i", str(path), "-vn", "-ac", "1", "-ar", str(rate), "-f", "f32le", "pipe:1"],
        capture_output=True, timeout=DECODE_TIMEOUT_S, preexec_fn=_limit, check=False,
    )
    if out.returncode != 0 or not out.stdout:
        raise ValueError("undecodable")
    return np.frombuffer(out.stdout, dtype=np.float32).copy()


def frame_rms(x: np.ndarray, rate: int, frame_s: float = 0.03) -> np.ndarray:
    n = max(1, int(rate * frame_s))
    usable = len(x) // n * n
    if usable == 0:
        return np.array([0.0])
    return np.sqrt(np.mean(x[:usable].reshape(-1, n) ** 2, axis=1))


def speech_bounds(x: np.ndarray, rate: int) -> tuple[int, int]:
    """Sample indices of the speech, with silence at both ends trimmed (small pads kept)."""
    frame = int(rate * 0.02)
    rms = frame_rms(x, rate, 0.02)
    peak = float(rms.max())
    if peak <= 0:
        return 0, 0
    loud = np.nonzero(rms > peak * 0.03)[0]  # within 30 dB of the loudest part
    start = max(0, loud[0] * frame - int(rate * 0.1))
    end = min(len(x), (loud[-1] + 1) * frame + int(rate * 0.2))
    return start, end


def clipped_share(x: np.ndarray) -> float:
    return float(np.mean(np.abs(x) >= CLIP_LEVEL)) if len(x) else 0.0


def snr_db(x: np.ndarray, rate: int) -> float:
    """Loud frames against quiet frames: the 90th against the 10th percentile of 30 ms frame levels."""
    rms = frame_rms(x, rate)
    speech, noise = np.percentile(rms, 90), np.percentile(rms, 10)
    return float(20 * np.log10(max(speech, 1e-9) / max(noise, 1e-6)))


def words(s: str) -> list[str]:
    return re.sub(r"[^a-z0-9' ]+", " ", s.lower().replace("’", "'")).split()


def word_error_rate(reference: str, heard: str) -> float:
    ref, hyp = words(reference), words(heard)
    if not ref:
        return 0.0 if not hyp else 1.0
    prev = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        cur = [i] + [0] * len(hyp)
        for j, h in enumerate(hyp, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (r != h))
        prev = cur
    return prev[-1] / len(ref)


def _edit_distance(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
        prev = cur
    return prev[-1]


def letters_score(reference: str, heard: str) -> float:
    """1 minus the character error rate on letters alone, spaces removed.

    Recognition often joins or splits short words ("shoe yam" -> "shuyam"); counting whole words would
    refuse the right person for that. Saying different words still scores low.
    """
    ref, hyp = "".join(words(reference)), "".join(words(heard))
    if not ref:
        return 0.0
    return max(0.0, 1.0 - _edit_distance(ref, hyp) / len(ref))
