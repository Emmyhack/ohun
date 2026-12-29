# Phase 0: prove the voice

No interface. The question is whether the engines sound like the speaker before anything else gets built.

## Steps

1. **Record (HUMAN).** One speaker, quiet room, no noise suppression. Save as WAV, 8 to 25 seconds each:
   - `samples/<speaker>/natural.wav`, `calm.wav`, `excited.wav`: read the matching passage in `passages.json`.
     If you change a word while reading, put the exact words in `<style>.txt` next to the clip.
   - `samples/<speaker>/controls/*.wav`: 4 to 6 other real lines in the same voice (any of `scripts.json`).
     These are the honest baseline for the blind test.
   - `sources/*.wav`: 10 voiceovers by **other people who agreed to this**, 25 seconds or shorter, for Seed VC.
2. **Qwen (GPU).** `uv run --project evals/qwen python evals/qwen/run.py --speaker <speaker>`
3. **Seed VC (GPU).** Set up as in `seedvc/NOTICE.md`, then
   `python3 evals/seedvc/run.py --speaker <speaker> --repo ~/seed-vc`
4. **Nigerian language candidates.** Not run until their licences are clear (see the checklist below).
5. **Blind test.** `python3 evals/listening/make_sheets.py --speaker <speaker> --listeners <10+ names>`.
   Send each listener `blind/clips/` and their own `forms/<name>.csv`. Never send `blind/key.csv`.
6. **Score.** Put the filled forms back in `forms/`, then `python3 evals/listening/score.py`.
7. **Consent threshold.** `uv run --project evals/consent python evals/consent/threshold.py`
   scores every pair of recordings in `samples/` with the speaker model the consent check will use, and
   suggests the threshold (spec section 9). Writes `out/consent/threshold.json`.
8. Record the results, `perf.json` from each engine, and the GPU price in `results.md`.

Gate, per engine and mode: at least 10 listeners who know the speaker, at least 70% say "that is them",
and mean naturalness of at least 3.5. If accent is the failure, try Qwen's single speaker fine tuning with
consented recordings before building further.

## HUMAN checklist

- [ ] Speaker recordings (step 1) and consent from everyone whose voice is used
- [ ] A rented CUDA GPU (start at 16 GB) with Python 3.12 and `uv`, plus `ffmpeg` and `sox` (`apt install ffmpeg sox`; Qwen warns without SoX)
- [ ] 10 or more listeners who know the speaker
- [ ] 9jaLingo: real model id, weights and licence for `naijalingo-tts`; base model licence for the Spark TTS checkpoint
- [ ] `Toadoum/naija-tts`: confirm its licence allows paid use
- [ ] A few real recordings from other people, for setting the consent speaker threshold (next step)
