"""Section 8 sample checks on synthetic audio (no models needed)."""

import numpy as np

from ohun_media import audio

RATE = 24000


def tone(seconds: float, level: float = 0.3, freq: float = 220.0) -> np.ndarray:
    t = np.arange(int(seconds * RATE)) / RATE
    # a "voice" that varies in loudness like speech, so loud and quiet frames differ
    envelope = 0.55 + 0.45 * np.sin(2 * np.pi * 2.5 * t)
    return (level * envelope * np.sin(2 * np.pi * freq * t)).astype(np.float32)


def silence(seconds: float) -> np.ndarray:
    return np.zeros(int(seconds * RATE), dtype=np.float32)


def test_trim_removes_silence_at_both_ends():
    x = np.concatenate([silence(2), tone(10), silence(3)])
    start, end = audio.speech_bounds(x, RATE)
    assert abs((end - start) / RATE - 10.3) < 0.2


def test_clipping_is_detected():
    x = tone(10)
    assert audio.clipped_share(x) <= audio.MAX_CLIPPED_SHARE
    assert audio.clipped_share(np.clip(x * 8, -1, 1)) > audio.MAX_CLIPPED_SHARE


def test_noise_lowers_snr():
    rng = np.random.default_rng(0)
    clean = tone(10)
    quiet_room = clean + rng.normal(0, 0.001, len(clean)).astype(np.float32)
    noisy_room = clean + rng.normal(0, 0.1, len(clean)).astype(np.float32)
    assert audio.snr_db(quiet_room, RATE) >= audio.MIN_SNR_DB
    assert audio.snr_db(noisy_room, RATE) < audio.MIN_SNR_DB


def test_word_error_rate():
    ref = "Every morning I walk to the junction."
    assert audio.word_error_rate(ref, "every morning I walk to the junction") == 0
    assert audio.word_error_rate(ref, "every morning I run to the junction") == 1 / 7
    assert audio.word_error_rate(ref, "") == 1
    assert audio.word_error_rate("don’t stop", "don't stop") == 0


def test_consent_words_tolerate_joined_words_but_not_other_words():
    phrase = "early apple garden motor chair shoe yam kettle"
    assert audio.letters_score(phrase, "early apple garden motor chair shuyam kettle") > 0.9
    assert audio.letters_score(phrase, phrase.upper() + ".") == 1
    assert audio.letters_score(phrase, "the quick brown fox jumps over the lazy dog") < 0.5
    assert audio.letters_score(phrase, "early apple garden") < 0.5  # only part of it
