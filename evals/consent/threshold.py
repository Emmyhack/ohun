"""Phase 0: choose the consent speaker threshold from real recordings (spec section 9, step 3).

Scores every pair of clips with the ECAPA speaker model that the consent check will use. Pairs from
the same person should score high and pairs from different people low; the threshold goes between.

  evals/samples/<speaker>/**/*.wav   every recording of each speaker (folder name = speaker)

  uv run --project evals/consent python evals/consent/threshold.py [--speakers tella misturah ...]

Writes evals/out/consent/pairs.csv and threshold.json. Needs at least 2 speakers with 2 clips each.
More speakers, more clips and different phones and rooms give a threshold you can trust.
"""

from __future__ import annotations

import argparse
import csv
import itertools
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf
import torch
from speechbrain.inference.speaker import EncoderClassifier

EVALS = Path(__file__).resolve().parent.parent
MODEL = "speechbrain/spkrec-ecapa-voxceleb"


def load_16k(path: Path) -> np.ndarray:
    with tempfile.NamedTemporaryFile(suffix=".wav") as tmp:
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(path), "-ac", "1", "-ar", "16000", tmp.name],
                       check=True, timeout=60)
        audio, _ = sf.read(tmp.name, dtype="float32")
    return audio


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--speakers", nargs="*", help="folder names under evals/samples, default all except smoketest")
    ap.add_argument("--root", type=Path, default=EVALS / "samples", help="folder of speaker folders")
    ap.add_argument("--target-false-accept", type=float, default=0.0,
                    help="largest share of different-person pairs allowed to pass, default 0")
    args = ap.parse_args()

    root = args.root
    names = args.speakers or sorted(p.name for p in root.iterdir() if p.is_dir() and not p.name.startswith(("_", "smoketest")))
    clips = [(n, p) for n in names for p in sorted((root / n).rglob("*.wav"))]
    counts = {n: sum(1 for c, _ in clips if c == n) for n in names}
    if sum(1 for v in counts.values() if v >= 2) < 2:
        raise SystemExit(f"need at least 2 speakers with 2 clips each, have {counts}")

    enc = EncoderClassifier.from_hparams(source=MODEL, savedir=str(EVALS / "out" / "consent" / "model"),
                                         run_opts={"device": "cpu"})
    emb = {}
    for n, p in clips:
        e = enc.encode_batch(torch.from_numpy(load_16k(p))[None]).squeeze().cpu().numpy()
        emb[p] = e / np.linalg.norm(e)

    rows = []
    for (na, pa), (nb, pb) in itertools.combinations(clips, 2):
        rows.append({"a": str(pa.relative_to(root)), "b": str(pb.relative_to(root)),
                     "same": na == nb, "score": round(float(emb[pa] @ emb[pb]), 4)})
    same = np.array([r["score"] for r in rows if r["same"]])
    diff = np.array([r["score"] for r in rows if not r["same"]])

    # Lowest threshold that lets through no more than the allowed share of different-person pairs.
    cut = float(np.quantile(diff, 1 - args.target_false_accept)) if args.target_false_accept else float(diff.max())
    threshold = round(cut + 0.01, 2)
    false_reject = float((same < threshold).mean())

    out = EVALS / "out" / "consent"
    out.mkdir(parents=True, exist_ok=True)
    with (out / "pairs.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: -r["score"]))
    result = {
        "model": MODEL, "speakers": counts,
        "same_pairs": len(same), "different_pairs": len(diff),
        "same_min": round(float(same.min()), 3), "same_median": round(float(np.median(same)), 3),
        "different_median": round(float(np.median(diff)), 3), "different_max": round(float(diff.max()), 3),
        "threshold": threshold,
        "false_reject_at_threshold": round(false_reject, 3),
        "note": "false_reject = share of same-person pairs that would fail consent. Too few speakers to trust "
                "this alone: add recordings from more people, phones and rooms before phase 2.",
    }
    (out / "threshold.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
