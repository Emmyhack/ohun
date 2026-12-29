"""Phase 0: convert the source recordings into one speaker's voice with Seed VC v2, in both modes.

Inputs:
  evals/sources/*.wav                     10 recordings, each 25 seconds or shorter
  evals/samples/<speaker>/natural.wav     the target voice
Outputs:
  evals/out/seedvc/<speaker>/<mode>/<source>.wav, manifest.csv, perf.json

Usage:
  python3 evals/seedvc/run.py --speaker emmanuel --repo ~/seed-vc
Timing includes model load on every clip, because the documented CLI loads it each time (see DECISIONS.md).
"""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import statistics
import subprocess
import tempfile
import time
from pathlib import Path

EVALS = Path(__file__).resolve().parent.parent
MODES = {"original": "false", "mine": "true"}  # delivery -> --convert-style
MAX_SOURCE_S = 25.0


def duration_s(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        check=True, capture_output=True, text=True, timeout=30,
    )
    return float(out.stdout.strip())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--speaker", required=True)
    ap.add_argument("--repo", required=True, type=Path, help="clone of github.com/Plachtaa/seed-vc")
    ap.add_argument("--python", type=Path, help="default: <repo>/.venv/bin/python")
    ap.add_argument("--steps", type=int, default=25)
    ap.add_argument("--sources", type=Path, default=EVALS / "sources", help="folder of recordings to convert")
    args = ap.parse_args()

    repo = args.repo.expanduser().resolve()
    py = args.python or repo / ".venv" / "bin" / "python"
    target = EVALS / "samples" / args.speaker / "natural.wav"
    sources = sorted(args.sources.glob("*.wav"))
    if not target.exists():
        raise SystemExit(f"missing {target}")
    if not sources:
        raise SystemExit(f"no recordings in {args.sources}")
    too_long = [s.name for s in sources if duration_s(s) > MAX_SOURCE_S]
    if too_long:
        raise SystemExit(f"over {MAX_SOURCE_S:.0f}s, trim these first: {too_long}")

    out = EVALS / "out" / "seedvc" / args.speaker
    rows = []
    for mode, convert_style in MODES.items():
        (out / mode).mkdir(parents=True, exist_ok=True)
        for src in sources:
            with tempfile.TemporaryDirectory() as tmp:
                t = time.perf_counter()
                subprocess.run(
                    [str(py), "inference_v2.py", "--source", str(src), "--target", str(target),
                     "--output", tmp, "--diffusion-steps", str(args.steps), "--length-adjust", "1.0",
                     "--convert-style", convert_style,
                     "--intelligibility-cfg-rate", "0.7", "--similarity-cfg-rate", "0.7"],
                    cwd=repo, check=True, timeout=900,
                )
                compute = time.perf_counter() - t
                produced = sorted(Path(tmp).rglob("*.wav"))
                if len(produced) != 1:
                    raise SystemExit(f"expected one wav from Seed VC, got {produced}")
                dest = out / mode / src.name
                shutil.move(produced[0], dest)
            src_d, out_d = duration_s(src), duration_s(dest)
            rows.append({
                "condition": f"seedvc-{mode}", "speaker": args.speaker, "item": src.stem, "group": "revoice",
                "style": "natural", "seed": "", "path": str(dest.relative_to(EVALS)),
                "duration_s": round(out_d, 3), "compute_s": round(compute, 3),
                "length_change_pct": round(100 * (out_d - src_d) / src_d, 2),
            })
            print(f"{mode:8} {src.name}: {out_d:.1f}s ({rows[-1]['length_change_pct']:+.2f}%) in {compute:.1f}s")

    with (out / "manifest.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    rtfs = [r["compute_s"] / r["duration_s"] for r in rows]
    perf = {"rtf_median_including_load": round(statistics.median(rtfs), 3),
            "max_abs_length_change_pct": max(abs(r["length_change_pct"]) for r in rows),
            "note": "Measure peak GPU memory with nvidia-smi while this runs; the CLI does not report it."}
    (out / "perf.json").write_text(json.dumps(perf, indent=2))
    print(json.dumps(perf, indent=2))


if __name__ == "__main__":
    main()
