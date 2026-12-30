"""The media engine (section 4.5 contract): sample checks and the consent check. Runs on CPU."""

import os
from pathlib import Path

import numpy as np
import soundfile as sf

from ohun_media import audio
from ohun_worker.contract import BadInput, EngineResult

OUT_RATE = 24000  # section 8: samples are stored as mono 24000 Hz WAV
ASR_RATE = 16000


class MediaEngine:
    key = "media"
    sample_rate = OUT_RATE

    def __init__(self) -> None:
        self.whisper_model = os.environ.get("MEDIA_WHISPER_MODEL", "small.en")
        self.cache_dir = os.environ.get("MEDIA_MODEL_DIR", str(Path.home() / ".cache" / "ohun-media"))

    def load(self) -> None:
        import torch
        from faster_whisper import WhisperModel
        from speechbrain.inference.speaker import EncoderClassifier

        torch.set_num_threads(max(1, (os.cpu_count() or 2) // 2))
        self.asr = WhisperModel(self.whisper_model, device="cpu", compute_type="int8")
        self.speaker = EncoderClassifier.from_hparams(
            source="speechbrain/spkrec-ecapa-voxceleb", savedir=f"{self.cache_dir}/ecapa", run_opts={"device": "cpu"})

    def run(self, kind: str, inputs: dict[str, Path], params: dict, workdir: Path) -> EngineResult:
        if kind != "voice_verify":
            raise BadInput("INVALID_REQUEST")
        if params.get("step") == "sample":
            return self.check_sample(inputs["source"], params["passage"], workdir)
        if params.get("step") == "consent":
            return self.check_consent(inputs["source"], inputs["natural"], params["phrase"])
        raise BadInput("INVALID_REQUEST")

    def transcribe(self, x16: np.ndarray) -> str:
        segments, _ = self.asr.transcribe(x16, language="en", beam_size=5, condition_on_previous_text=False)
        return " ".join(s.text.strip() for s in segments)

    def embed(self, x16: np.ndarray) -> np.ndarray:
        import torch
        e = self.speaker.encode_batch(torch.from_numpy(x16)[None]).squeeze().cpu().numpy()
        return e / np.linalg.norm(e)

    def check_sample(self, source: Path, passage: str, workdir: Path) -> EngineResult:
        try:
            x = audio.decode(source, OUT_RATE)
            x16 = audio.decode(source, ASR_RATE)
        except ValueError:
            raise BadInput("UPLOAD_INVALID") from None
        if audio.clipped_share(x) > audio.MAX_CLIPPED_SHARE:
            raise BadInput("SAMPLE_CLIPPED")
        start, end = audio.speech_bounds(x, OUT_RATE)
        seconds = (end - start) / OUT_RATE
        if seconds < audio.MIN_SECONDS:
            raise BadInput("SAMPLE_TOO_SHORT")
        if seconds > audio.MAX_SECONDS:
            raise BadInput("SAMPLE_TOO_LONG")
        speech = x[start:end]
        snr = audio.snr_db(speech, OUT_RATE)
        if snr < audio.MIN_SNR_DB:
            raise BadInput("SAMPLE_TOO_NOISY")
        k = ASR_RATE / OUT_RATE
        wer = audio.word_error_rate(passage, self.transcribe(x16[int(start * k):int(end * k)]))
        if wer > audio.MAX_SAMPLE_WER:
            raise BadInput("SAMPLE_WORDS_MISMATCH")
        out = workdir / "sample.wav"
        sf.write(out, speech, OUT_RATE, subtype="PCM_16")
        return EngineResult(out, int(seconds * 1000), {"snr_db": round(snr, 1), "wer": round(wer, 3)})

    def check_consent(self, source: Path, natural: Path, phrase: str) -> EngineResult:
        try:
            said = audio.decode(source, ASR_RATE)
            ref = audio.decode(natural, ASR_RATE)
        except ValueError:
            raise BadInput("UPLOAD_INVALID") from None
        start, end = audio.speech_bounds(said, ASR_RATE)
        if end - start < ASR_RATE:  # under a second of speech: nothing to check
            return EngineResult(None, 0, {"transcript_score": 0.0, "speaker_score": 0.0})
        said = said[start:end]
        words_score = max(0.0, 1.0 - audio.word_error_rate(phrase, self.transcribe(said)))
        speaker_score = float(self.embed(said) @ self.embed(ref))
        # Scores only: the API applies the thresholds, so they live in one place.
        return EngineResult(None, 0, {"transcript_score": round(words_score, 4), "speaker_score": round(speaker_score, 4)})
