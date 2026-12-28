"""Build a blind listening test from engine outputs plus real control recordings.

Every clip is converted to the same loudness and sample rate and given a random name, so file
details cannot reveal which engine made it. Each listener gets the clips in their own random order.

  python3 evals/listening/make_sheets.py --speaker emmanuel --listeners ada bola chidi ...

Real controls: evals/samples/<speaker>/controls/*.wav, recordings NOT used as references.
Writes evals/blind/clips/*.wav (share with listeners), evals/blind/key.csv (do NOT share),
and evals/forms/<listener>.csv (one per listener, to fill in).
"""

from __future__ import annotations

import argparse
import csv
import random
import secrets
import shutil
import subprocess
from pathlib import Path

EVALS = Path(__file__).resolve().parent.parent


def level(src: Path, dest: Path) -> None:
    subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(src),
         "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le", str(dest)],
        check=True, timeout=120,
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--speaker", required=True)
    ap.add_argument("--listeners", nargs="+", required=True, help="short names, at least 10")
    args = ap.parse_args()
    if len(args.listeners) < 10:
        print(f"warning: {len(args.listeners)} listeners; the gate needs at least 10")

    items = []
    for manifest in sorted((EVALS / "out").glob(f"*/{args.speaker}/manifest.csv")):
        with manifest.open() as f:
            items += [{"condition": r["condition"], "item": r["item"], "src": EVALS / r["path"]}
                      for r in csv.DictReader(f)]
    controls = sorted((EVALS / "samples" / args.speaker / "controls").glob("*.wav"))
    items += [{"condition": "real", "item": c.stem, "src": c} for c in controls]
    if not items:
        raise SystemExit("nothing to test: run an engine first")
    if not controls:
        print("warning: no real controls, see DECISIONS.md")

    blind, forms = EVALS / "blind", EVALS / "forms"
    shutil.rmtree(blind, ignore_errors=True)
    shutil.rmtree(forms, ignore_errors=True)
    (blind / "clips").mkdir(parents=True)
    forms.mkdir()

    for it in items:
        it["clip"] = secrets.token_hex(4)
        level(it["src"], blind / "clips" / f"{it['clip']}.wav")
    with (blind / "key.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["clip", "condition", "item"])
        w.writerows([it["clip"], it["condition"], it["item"]] for it in items)

    for name in args.listeners:
        order = [it["clip"] for it in items]
        random.SystemRandom().shuffle(order)
        with (forms / f"{name}.csv").open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["order", "clip", "that_is_them (yes/no)", "naturalness (1-5)", "notes"])
            w.writerows([i + 1, c, "", "", ""] for i, c in enumerate(order))
    print(f"{len(items)} clips, {len(args.listeners)} forms. Share evals/blind/clips and one form per listener.")


if __name__ == "__main__":
    main()
