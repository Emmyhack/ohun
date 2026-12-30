"""Qwen3 TTS Base behind the engine contract (section 4.5).

The Base model takes no style instructions: style comes from the reference clip, one sample per style.
The model loads once per process; voice prompts are kept in a small in-memory cache keyed by sample, never on disk.
"""

import os
import secrets
from collections import OrderedDict
from pathlib import Path

import numpy as np
import soundfile as sf

from ohun_qwen.quality import Check, length_ok
from ohun_worker.contract import BadInput, EngineResult
from ohun_worker.text_match import align_times, expand_heard, word_error_rate

MODEL_ID = "Qwen/Qwen3-TTS-12Hz-1.7B-Base"
PROMPT_CACHE = 32
FADE_S = 0.01


def pick_device() -> str:
    import torch
    wanted = os.environ.get("QWEN_DEVICE", "auto")
    if wanted != "auto":
        return wanted
    if torch.cuda.is_available():
        return "cuda:0"
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"


class QwenEngine:
    key = "qwen"
    sample_rate = 24000

    def __init__(self) -> None:
        self.prompts: OrderedDict[str, object] = OrderedDict()
        self.asr_model = os.environ.get("QWEN_ASR_MODEL", "small")

    def load(self) -> None:
        import torch
        from faster_whisper import WhisperModel
        from qwen_tts import Qwen3TTSModel

        self.device = pick_device()
        attn = os.environ.get("QWEN_ATTN") or ("flash_attention_2" if self.device.startswith("cuda") and _has_flash()
                                               else "sdpa")
        self.model = Qwen3TTSModel.from_pretrained(MODEL_ID, device_map=self.device, dtype=torch.bfloat16,
                                                   attn_implementation=attn)
        cuda = self.device.startswith("cuda")  # faster-whisper runs on CUDA or CPU, not MPS
        self.asr = WhisperModel(self.asr_model, device="cuda" if cuda else "cpu",
                                compute_type="float16" if cuda else "int8")

    def prompt(self, sample_id: str, path: Path, ref_text: str):
        if sample_id in self.prompts:
            self.prompts.move_to_end(sample_id)
            return self.prompts[sample_id]
        p = self.model.create_voice_clone_prompt(ref_audio=str(path), ref_text=ref_text, x_vector_only_mode=False)
        self.prompts[sample_id] = p
        while len(self.prompts) > PROMPT_CACHE:
            self.prompts.popitem(last=False)
        return p

    def speak(self, text: str, language: str, prompt, seed: int) -> np.ndarray:
        import torch
        torch.manual_seed(seed)
        wavs, sr = self.model.generate_voice_clone(text=[text], language=[language], voice_clone_prompt=prompt)
        wav = np.asarray(wavs[0], dtype=np.float32).squeeze()
        if sr != self.sample_rate:
            raise RuntimeError(f"unexpected sample rate {sr}")
        n = min(len(wav) // 2, int(FADE_S * sr))
        if n:
            ramp = np.linspace(0, 1, n, dtype=np.float32)
            wav[:n] *= ramp
            wav[-n:] *= ramp[::-1]
        return wav

    def listen(self, wav: np.ndarray, language: str, text: str = "") -> list[tuple[str, int, int]]:
        x16 = _resample(wav, self.sample_rate, 16000)
        # Names the recogniser may not know (Lagos, Yaba, Chukwuemeka) are passed as hotwords. Only names:
        # passing the whole line would let it "hear" whatever was expected and hide real mistakes.
        names = sorted({w.strip(".,!?;:\"'()") for w in text.split()[1:] if w[:1].isupper()} - {""})
        segments, _ = self.asr.transcribe(x16, language=_lang_code(language), word_timestamps=True, beam_size=5,
                                          condition_on_previous_text=False, vad_filter=False,
                                          hotwords=" ".join(names) or None)
        return [(w.word.strip(), int(w.start * 1000), int(w.end * 1000)) for s in segments for w in (s.words or [])]

    def run(self, kind: str, inputs: dict[str, Path], params: dict, workdir: Path) -> EngineResult:
        if kind != "tts_segment":
            raise BadInput("INVALID_REQUEST")
        text, language = params["text"], params.get("language", "English")
        asked = text.split()
        prompt = self.prompt(params["sample_id"], inputs["sample"], params["ref_text"])
        best = None
        for attempt, seed in enumerate((int(params["seed"]), secrets.randbelow(2**31))):
            wav = self.speak(text, language, prompt, seed)
            ms = int(len(wav) * 1000 / self.sample_rate)
            heard = expand_heard(self.listen(wav, language, text), asked)
            check = Check(word_error_rate(text, " ".join(w for w, _, _ in heard)), length_ok(len(asked), ms))
            if best is None or check.better_than(best[0]):
                best = (check, wav, ms, heard, seed)
            if check.passed:
                break
        check, wav, ms, heard, seed = best
        out = workdir / "take.wav"
        sf.write(out, wav, self.sample_rate, subtype="PCM_16")
        return EngineResult(out, ms, {
            "words": align_times(asked, heard, ms), "wer": round(check.wer, 4), "needs_review": not check.passed,
            "seed": seed, "attempts": attempt + 1,
        })


def _has_flash() -> bool:
    try:
        import flash_attn  # noqa: F401
        return True
    except ImportError:
        return False


def _lang_code(language: str) -> str:
    return {"English": "en", "Chinese": "zh", "Japanese": "ja", "Korean": "ko", "German": "de", "French": "fr",
            "Russian": "ru", "Portuguese": "pt", "Spanish": "es", "Italian": "it"}.get(language, "en")


def _resample(x: np.ndarray, src: int, dst: int) -> np.ndarray:
    if src == dst:
        return x
    n = int(len(x) * dst / src)
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)
