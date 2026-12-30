"""Section 8, quality check on every take: retry once if the words or the length are off; then ask for a listen."""

from dataclasses import dataclass

MAX_WER = 0.15
SECONDS_PER_WORD = 0.4
LENGTH_RANGE = (0.4, 2.5)  # a take shorter or longer than this share of the expected length is "far outside"


@dataclass
class Check:
    wer: float
    length_ok: bool

    @property
    def passed(self) -> bool:
        return self.wer <= MAX_WER and self.length_ok

    def better_than(self, other: "Check") -> bool:
        return (self.passed, self.length_ok, -self.wer) > (other.passed, other.length_ok, -other.wer)


def length_ok(words: int, duration_ms: int) -> bool:
    expected = max(0.6, words * SECONDS_PER_WORD)
    ratio = duration_ms / 1000 / expected
    return LENGTH_RANGE[0] <= ratio <= LENGTH_RANGE[1]
