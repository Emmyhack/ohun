"""Phase 0: run the 20 fixed scripts through Qwen3 TTS for one speaker.

Inputs:
  evals/samples/<speaker>/<style>.wav   one reading of evals/passages.json[style]
  evals/samples/<speaker>/<style>.txt   optional exact transcript, if the reading differed from the passage

Outputs:
  evals/out/qwen/<speaker>/<script_id>.wav
  evals/out/qwen/<speaker>/manifest.csv   one row per clip, used by the listening kit
  evals/out/qwen/<speaker>/perf.json      load time, real-time factor, peak memory

Usage (on the GPU machine):
  uv run --project evals/qwen python evals/qwen/run.py --speaker emmanuel
"""

from __future__ import annotations

import argparse
import csv
import json
import platform
import statistics
import time
from pathlib import Path

import soundfile as sf
import torch
from huggingface_hub import snapshot_download
from qwen_tts import Qwen3TTSModel

EVALS = Path(__file__).resolve().parent.parent
MODEL_ID = "Qwen/Qwen3-TTS-12Hz-1.7B-Base"
STYLES = ("natural", "calm", "excited")


def peak_memory_mb(device: str) -> float | None:
    if device.startswith("cuda"):
        return torch.cuda.max_memory_allocated() / 2**20
    if device == "mps":
        return torch.mps.driver_allocated_memory() / 2**20
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--speaker", required=True)
    ap.add_argument("--device", default="cuda:0", help="cuda:0 for real measurements; mps only to smoke test")
    ap.add_argument("--attn", default="flash_attention_2", help="use sdpa if flash attention is not installed")
    ap.add_argument("--only", nargs="*", help="script ids to run, default all")
    args = ap.parse_args()

    samples = EVALS / "samples" / args.speaker
    out = EVALS / "out" / "qwen" / args.speaker
    out.mkdir(parents=True, exist_ok=True)
    passages = json.loads((EVALS / "passages.json").read_text())
    scripts = json.loads((EVALS / "scripts.json").read_text())
    if args.only:
        scripts = [s for s in scripts if s["id"] in args.only]

    refs: dict[str, tuple[Path, str]] = {}
    for style in STYLES:
        wav = samples / f"{style}.wav"
        if not wav.exists():
            continue
        txt = samples / f"{style}.txt"
        refs[style] = (wav, txt.read_text().strip() if txt.exists() else passages[style])
    if "natural" not in refs:
        raise SystemExit(f"missing {samples / 'natural.wav'}: natural is required")

    model_dir = snapshot_download(MODEL_ID)  # download first, so load_s measures loading only
    t0 = time.perf_counter()
    model = Qwen3TTSModel.from_pretrained(
        model_dir,
        device_map=args.device,
        dtype=torch.bfloat16,
        attn_implementation=args.attn,
    )
    load_s = time.perf_counter() - t0

    prompts = {
        style: model.create_voice_clone_prompt(ref_audio=str(wav), ref_text=text, x_vector_only_mode=False)
        for style, (wav, text) in refs.items()
    }

    rows, rtfs = [], []
    for i, s in enumerate(scripts):
        style = s["style"] if s["style"] in prompts else "natural"  # same fallback as the product
        seed = 1000 + i
        torch.manual_seed(seed)
        t = time.perf_counter()
        wavs, sr = model.generate_voice_clone(
            text=[s["say"]], language=["English"], voice_clone_prompt=prompts[style],
        )
        gen_s = time.perf_counter() - t
        path = out / f"{s['id']}.wav"
        sf.write(path, wavs[0], sr)
        dur_s = len(wavs[0]) / sr
        rtfs.append(gen_s / dur_s)
        rows.append({
            "condition": "qwen", "speaker": args.speaker, "item": s["id"], "group": s["group"],
            "style": style, "seed": seed, "path": str(path.relative_to(EVALS)),
            "duration_s": round(dur_s, 3), "compute_s": round(gen_s, 3),
        })
        print(f"{s['id']} {style:8} {dur_s:5.1f}s audio in {gen_s:5.1f}s")

    # A partial run (--only) replaces its own lines and keeps every other line already made.
    manifest = out / "manifest.csv"
    if args.only and manifest.exists():
        with manifest.open() as f:
            done = {r["item"]: r for r in csv.DictReader(f)}
        done.update({r["item"]: r for r in rows})
        rows = [done[k] for k in sorted(done)]
    with manifest.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    perf = {
        "model": MODEL_ID, "device": args.device,
        "gpu": torch.cuda.get_device_name(0) if args.device.startswith("cuda") else platform.processor(),
        "load_s": round(load_s, 1),
        "lines_measured": len(rtfs),
        "rtf_median": round(statistics.median(rtfs), 3),
        "rtf_max": round(max(rtfs), 3),
        "peak_memory_mb": peak_memory_mb(args.device),
        "styles_recorded": sorted(refs),
        "note": "rtf = compute seconds per second of audio. Cost per minute = rtf * 60 * GPU price per second.",
    }
    (out / "perf.json").write_text(json.dumps(perf, indent=2))
    print(json.dumps(perf, indent=2))


if __name__ == "__main__":
    main()
