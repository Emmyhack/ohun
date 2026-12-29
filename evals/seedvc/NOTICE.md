# Seed VC evaluation (GPL 3.0 boundary)

Seed VC is licensed GPL 3.0. Nothing in this folder imports it. `run.py` starts the Seed VC
repository's own `inference_v2.py` as a separate process, in that repository's own Python environment.
Do not import Seed VC from any other part of Ohun. The phase 5 worker lives in `workers/seedvc`,
licensed GPL 3.0, and talks to the rest of the system only over HTTP.

HUMAN: a lawyer must confirm this arrangement before launch.

Setup on the GPU machine (seed-vc 0.4.3 needs numpy below 2, so it gets its own environment):

    git clone https://github.com/Plachtaa/seed-vc ~/seed-vc
    cd ~/seed-vc && git checkout 51383efd921027683c89e5348211d93ff12ac2a8
    python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt

The repository has no version tags, so pin the commit above (the newest on 29 December 2026, from
20 April 2025). The PyPI package `seed-vc` 0.4.3 is a separate release; phase 0 uses the repository's
`inference_v2.py` because that is the documented entry point.

Dry run on a Mac (no CUDA), only to check the pipeline: use `requirements-mac.txt` with torch 2.5.1
instead of the nightly build, and run on CPU, because Apple's GPU cannot run one of Seed VC's layers
("Output channels > 65536 not supported"). Pass `--python` a wrapper that sets
`torch.backends.mps.is_available = lambda: False` before running the script. Timings from a Mac mean nothing.
