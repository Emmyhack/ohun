"""FAKE_ENGINES=true (section 13): a short generated tone after a delay, so everything runs without a GPU."""

import math
import os
import struct
import time
import wave
from pathlib import Path

from ohun_worker.contract import EngineResult


class FakeEngine:
    sample_rate = 24000

    def __init__(self, key: str):
        self.key = key
        self.delay_s = float(os.environ.get("FAKE_DELAY_S", "2"))

    def load(self) -> None:
        pass

    def run(self, kind: str, inputs: dict[str, Path], params: dict, workdir: Path) -> EngineResult:
        time.sleep(self.delay_s)
        seconds, freq = 1.5, 440.0
        n = int(seconds * self.sample_rate)
        fade = int(0.01 * self.sample_rate)  # 10 ms fades, no clicks
        frames = bytearray()
        for i in range(n):
            env = min(1.0, i / fade, (n - 1 - i) / fade)
            frames += struct.pack("<h", int(0.2 * env * 32767 * math.sin(2 * math.pi * freq * i / self.sample_rate)))
        out = workdir / "out.wav"
        with wave.open(str(out), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(self.sample_rate)
            w.writeframes(bytes(frames))
        return EngineResult(out, int(seconds * 1000), {"fake": True})
