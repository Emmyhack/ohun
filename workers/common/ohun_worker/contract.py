"""The engine contract (section 4.5). The rest of the system never sees an engine's own API."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol


@dataclass
class EngineResult:
    wav_path: Path | None  # None for checks that produce no audio, such as consent
    duration_ms: int
    metadata: dict = field(default_factory=dict)


class BadInput(Exception):
    """The job's input is wrong, so retrying cannot help. Fails the job at once (section 6)."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class SpeechEngine(Protocol):
    key: str
    sample_rate: int

    def load(self) -> None: ...

    def run(self, kind: str, inputs: dict[str, Path], params: dict, workdir: Path) -> EngineResult: ...
