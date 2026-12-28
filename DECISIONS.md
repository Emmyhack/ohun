# Decisions

Changes from the build specification, and why.

## Phase 0

- **Listening gate when there are more than 10 listeners.** The spec says "7 of 10". A listener counts as
  "that is them" for an engine when most of their answers for that engine's clips are yes. The gate needs
  at least 10 listeners, and at least 70% of them must say yes. Mean naturalness is averaged over every rating.
- **Real recordings as controls.** The blind test mixes in real recordings of the speaker that were not used as
  references. Without them we cannot tell a weak engine from a listener who struggles to recognise the voice.
  Controls are scored on their own and never count towards an engine's pass.
- **Seed VC in phase 0 uses the documented CLI once per clip.** Its timing therefore includes model load.
  The worker in phase 5 loads the model once, following `app_vc_v2.py`. Phase 0 inputs must be 25 seconds or
  shorter, so no splitting is needed yet.
- **Engine input is the prepared text.** Each fixed script has `text` (what the user typed) and `say`
  (written out by hand, the way the phase 3 text preparation will do it), so the engine is tested on what it
  will really receive.
