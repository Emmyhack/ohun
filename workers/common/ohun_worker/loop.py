"""Claim loop, heartbeat and file transfer (section 5).

Workers pull work and open no ports. They hold no database password and no bucket keys: a claimed
job comes with short-lived signed links for exactly the files it needs. Local files are cleared
after every job (section 9).
"""

import logging
import signal
import tempfile
import threading
import time
from pathlib import Path

import httpx

from ohun_worker.contract import BadInput, SpeechEngine

log = logging.getLogger("ohun.worker")
HEARTBEAT_S = 30
IDLE_MIN_S, IDLE_MAX_S = 1.0, 10.0


class Worker:
    def __init__(self, engine: SpeechEngine, api_url: str, token: str, client: httpx.Client | None = None):
        self.engine = engine
        self.http = client or httpx.Client(base_url=api_url, timeout=30,
                                           headers={"authorization": f"Bearer {token}"})
        # Signed links go to storage, which must never see the worker token: use a separate client.
        self.files = httpx.Client(timeout=120)
        self.stopping = threading.Event()

    def stop(self, *_) -> None:
        self.stopping.set()

    def run_forever(self) -> None:
        signal.signal(signal.SIGTERM, self.stop)
        signal.signal(signal.SIGINT, self.stop)
        self.engine.load()
        idle = IDLE_MIN_S
        while not self.stopping.is_set():
            try:
                worked = self.run_once()
            except httpx.HTTPError as e:
                log.warning("API unreachable: %s", type(e).__name__)
                worked = False
            idle = IDLE_MIN_S if worked else min(idle * 2, IDLE_MAX_S)
            if not worked:
                self.stopping.wait(idle)

    def run_once(self) -> bool:
        r = self.http.post("/internal/jobs/claim")
        if r.status_code == 204:
            return False
        r.raise_for_status()
        job = r.json()
        lease = {"id": job["id"], "lease_token": job["lease_token"]}
        lost = threading.Event()
        done = threading.Event()

        def beat() -> None:
            while not done.wait(HEARTBEAT_S):
                try:
                    if not self.http.post("/internal/jobs/heartbeat", json=lease).json()["ok"]:
                        lost.set()
                        return
                except httpx.HTTPError:
                    pass  # the lease has 90 seconds; try again next beat

        beater = threading.Thread(target=beat, daemon=True)
        beater.start()
        try:
            with tempfile.TemporaryDirectory(prefix="ohun-job-") as tmp:
                workdir = Path(tmp)
                inputs = {name: self._download(url, workdir / name) for name, url in job["inputs"].items()}
                try:
                    result = self.engine.run(job["kind"], inputs, job["params"], workdir)
                except BadInput as e:
                    self._post("/internal/jobs/fail", {**lease, "code": e.code, "retryable": False})
                    return True
                except Exception:
                    log.exception("engine failed on job %s", job["id"])
                    self._post("/internal/jobs/fail", {**lease, "code": "ENGINE_FAILED", "retryable": True})
                    return True
                if lost.is_set():
                    log.warning("lost the lease on %s; throwing the result away", job["id"])
                    return True
                if result.wav_path is not None:
                    self.files.put(job["output"]["put_url"], content=result.wav_path.read_bytes(),
                                   headers={"content-type": "audio/wav"}).raise_for_status()
                ok = self._post("/internal/jobs/complete",
                                {**lease, "duration_ms": result.duration_ms, "metadata": result.metadata,
                                 "has_output": result.wav_path is not None})
                if not ok:
                    log.warning("job %s was no longer ours; result refused", job["id"])
                return True
        finally:
            done.set()

    def _download(self, url: str, dest: Path) -> Path:
        with self.files.stream("GET", url) as r:
            r.raise_for_status()
            with dest.open("wb") as f:
                for chunk in r.iter_bytes():
                    f.write(chunk)
        return dest

    def _post(self, path: str, body: dict) -> bool:
        r = self.http.post(path, json=body)
        r.raise_for_status()
        return bool(r.json()["ok"])
