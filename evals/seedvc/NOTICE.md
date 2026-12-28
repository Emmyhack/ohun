# Seed VC evaluation (GPL 3.0 boundary)

Seed VC is licensed GPL 3.0. Nothing in this folder imports it. `run.py` starts the Seed VC
repository's own `inference_v2.py` as a separate process, in that repository's own Python environment.
Do not import Seed VC from any other part of Ohun. The phase 5 worker lives in `workers/seedvc`,
licensed GPL 3.0, and talks to the rest of the system only over HTTP.

HUMAN: a lawyer must confirm this arrangement before launch.

Setup on the GPU machine (seed-vc 0.4.3 needs numpy below 2, so it gets its own environment):

    git clone https://github.com/Plachtaa/seed-vc ~/seed-vc
    cd ~/seed-vc && python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
