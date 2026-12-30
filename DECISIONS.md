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

## Phase 1

- **Started before the phase 0 gate passed.** The owner chose this on 30 December 2026 while phase 0 waits on
  recordings, consent, listeners and a GPU. Phase 1 runs on fake engines only, and every engine sits behind the
  section 4.5 contract, so a phase 0 result can change the engine without changing this foundation.
- **`app.worker_tokens` (migration 0002).** Section 9 asks for per-worker tokens, stored hashed, scoped to one
  engine and easy to rotate; section 6 has no table for them. `python -m app.cli issue-worker-token <engine> <label>`
  prints a token once; `revoke-worker-tokens <engine>` rotates.
- **`POST /v1/dev/fake-jobs`, only when `FAKE_ENGINES=true`.** Every section 7 route that starts work needs a voice,
  and voices arrive in phase 2, so the phase 1 gate ("a signed in user starts a fake job") has no route of its own.
  It follows every section 7 rule (owner, Idempotency-Key, 202, credits) and is removed in phase 3.
- **Test credit.** With fake engines on, a user's first fake job grants 10 minutes once (`external_ref`
  `test-grant:<user>`), so the reserve and release rules run for real before payments exist in phase 6.
- **Output files are named `jobs/<job id>/<lease token>.wav`.** Each attempt writes its own random name, so a late
  worker can never overwrite a newer attempt, and complete checks that exact file exists.
- **Local storage driver.** Files live in `.data/bucket` and the API serves them at `/v1/files/<key>` behind
  HMAC-signed links that last at most 10 minutes. New setting `STORAGE_SIGNING_KEY`. The S3 driver arrives with the
  first real engine.
- **Section 6 SQL is copied, not retyped.** `migrations/sql/0001_schema.sql` and `app/services/claim.sql` are
  extracted from `llm.txt`. asyncpg will not run many statements as one prepared statement, so migrations run the
  file through asyncpg's simple query protocol.
- **One `DATABASE_URL`.** It is a plain `postgresql://` URL; the API adds the asyncpg driver name itself.
- **Sign-in codes by email use nodemailer** when `SMTP_URL` is set. Without it, outside production, the code
  prints in the web server's terminal. New setting `MAIL_FROM`.
- **Browser JWT lasts 5 minutes** (Better Auth's default is 15). FastAPI reads the key set from
  `<APP_URL>/api/auth/jwks`; `AUTH_JWKS_URL` overrides the address (compose uses the internal one).
- **Typed API client.** `apps/api/openapi.json` is exported from FastAPI and `openapi-typescript` turns it into
  `apps/web/src/lib/api/schema.d.ts` (`npm run api:types`).
- **Next.js 16.5 turns on Cache Components.** Following its own guide, the session is read inside a `<Suspense>`
  boundary, `proxy.ts` sends visitors with no session cookie to sign in, and `/` redirects to `/projects` in
  `next.config.ts` until the phase 6 landing page.
- **Theme colours.** Section 11's control outline, error, success and warning colours map to Astryx's semantic
  tokens (`--color-border-control`, `--color-text-error` and so on) so components use them; only the spoken-word
  yellow stays a local token. `astryx doctor` warns that the theme imports no font stylesheet: the fonts load in
  `globals.css`, exactly as section 11 gives it.
- **Hallmark and 21st.dev are not installed yet.** Phase 1 has no screen they are needed for; 21st.dev also needs
  the owner to sign in (HUMAN).
- **`compose.yaml` is written but not yet run**: Docker was not running on the build machine. `./dev.sh` is the
  tested one-command start.

## Phase 2

- **The media worker is always real.** `FAKE_ENGINES=true` fakes only the GPU engines. Sample checks and the
  consent check run on CPU with ffmpeg, faster-whisper 1.2.1 (`small.en`, set by `MEDIA_WHISPER_MODEL`) and the
  speechbrain 1.1.2 ECAPA model, because a faked consent check would prove nothing. It has its own token,
  `MEDIA_WORKER_TOKEN`.
- **Sample checks and consent checks are both `voice_verify` jobs** on the `media` engine, told apart by
  `params.step` (`sample` or `consent`). Section 6 has no other job kind for them. They cost no credit.
- **Job follow-up runs in the queue's transaction.** When a job completes or finally fails, a per-kind hook writes
  the sample, the consent scores or the voice status in the same transaction as the result (section 6).
  Jobs that make no audio (consent) complete with `has_output: false`.
- **New error code `SAMPLE_WORDS_MISMATCH`.** Section 8 asks for another recording when the words differ from the
  passage, and section 7's list has no code for it. Also `UPLOAD_INVALID` for files that are not one audio stream
  in an allowed format.
- **`uploads.voice_id` and `uploads.content_type` (migration 0003).** Every upload is tied to its voice once used,
  so deleting a voice can find all of its audio. Unused uploads expire after an hour and the minute sweep erases them.
- **The cleaned sample is the only copy kept.** After a sample passes, the original upload is erased; a failed
  sample keeps nothing. The consent recording is kept until the voice is deleted, as section 9 describes.
- **Deleting a voice erases its audio at once**, rather than within 24 hours: samples, uploads and consent
  recordings, and it cancels the voice's waiting jobs. The consent record stays, without audio. A result that
  arrives late for a deleted voice is thrown away with its file.
- **Thresholds.** Speaker match `CONSENT_SPEAKER_THRESHOLD` = 0.5 and words `CONSENT_WORDS_MIN_SCORE` = 0.8 are
  provisional. Section 9 says to set the speaker threshold from real pairs in phase 0; run
  `evals/consent/threshold.py` once the four participants have consented, then set it. In the phase 2 gate, computer
  voice B reading the phrase scored 0.01 to 0.02 against voice A's sample, and A scored 0.71 to 0.83.
- **Consent policy version `2026-12-30-draft`** until a lawyer reviews the consent text (HUMAN, section 9).
- **Passages for story, sales and serious are new**; natural, calm and excited match `evals/passages.json`.
- **Access logs drop query strings**, so signed links never reach the logs (section 9). Worker logs no longer
  print request lines for the same reason.
- **Browser WebM has no length in its header.** Chrome's MediaRecorder writes WebM as a stream, so ffprobe reports
  no duration. The upload check now reads where the last audio packet ends. Without this, every Chrome recording
  was refused as "too long" (found by the headless browser run).
- **The voice screen ends by playing the natural sample**, not a line spoken in the new voice (section 13). Speech
  arrives in phase 3; swap it in then.
- **Errors carry their message.** Jobs return `error_message` and voices return `reject_message` from the API's
  single list of messages, so the web app keeps no second copy of the wording.
- **Recorder.** WebM with Opus where supported, MP4 with AAC on Safari; recording stops after 30 seconds. A muted or
  ended microphone track (a call, another app) or an interrupted Safari audio context stops the recording and asks
  for another. The level meter's advice comes from the loudest point of the last 1.5 seconds.
- **UI check, not a test file.** The voice screens were driven end to end in headless Chrome with a fake microphone
  playing computer voices: the right voice was made ready (words 1.0, speaker 0.76), a different voice was refused
  with "That voice doesn't match your samples." (speaker 0.02), deleting left no audio in the bucket, and there
  were no browser errors. Playwright is not a project dependency yet; add it when there is CI.
- **Consent words pass mark is strict for short phrases.** At 0.8, an 8 or 9 word phrase allows one misheard word.
  A computer voice cut off at the start scored 0.78 and was refused. Revisit with the phase 0 recordings.

## Phase 3

- **Text preparation is our own code** (`apps/api/app/services/text.py`), not `num2words` (LGPL). It reads naira
  and kobo, other currencies, scales ("₦2.5 million", "₦5bn"), percentages, ordinals, years ("nineteen ninety
  nine", "two thousand and five"), day/month/year dates as written in Nigeria, "1 March 2026", times, ranges, phone
  numbers digit by digit, and common abbreviations. Numbers use "and" after hundreds, as in Nigerian and British
  English. Every spoken word keeps the index of the user's word it came from, so word timings highlight the
  user's own text.
- **Lines are sentences.** Each line of the script is split into sentences, and long sentences at the comma
  nearest the middle. A sentence over 300 characters with no comma is refused with `LINE_TOO_LONG`.
- **Unchanged lines keep their takes, and so do edited ones.** `PUT /projects/{id}/script` diffs old lines with
  new: equal lines keep everything; a replaced line keeps its takes and shows "Changed" with the old audio
  playable; removed lines lose their takes and audio, and their waiting jobs are cancelled and refunded.
- **The newest finished take becomes active.** Choosing an older take is `PATCH /segments/{id}`.
- **Generate is all or nothing on credit.** Every line is reserved in one transaction, so a user who can afford
  three of four lines gets none and a plain message. Repeating the same Idempotency-Key returns the same jobs.
  Credit held per line is about 0.45 seconds a word; the real length is charged.
- **The quality check runs inside the Qwen worker**: generate, transcribe with faster-whisper, compare with the
  prepared text; above 15 percent word error, or a length outside 0.4 to 2.5 times the expected, one retry with a
  new seed; the better take is kept and `needs_review` set if it still fails. Recognition writes numbers as digits,
  so the worker spells them out the way they were asked for before scoring (a small copy of the API's number
  reading lives in `workers/common/ohun_worker/text_match.py`, because workers do not import the API).
- **Recognition model** for the check is faster-whisper `small` (multilingual, for every Qwen language), on CUDA
  when there is one and on CPU otherwise. faster-whisper has no MPS support.
- **Qwen on this Mac (MPS)**: loads in about 21 seconds and makes speech at roughly 0.5 to 0.6 times real time
  per line including the check. Phase 0 still needs the real GPU numbers.
- **`numpy<2.6` and `numba>=0.68` in the Qwen worker.** Without the cap uv chose NumPy 2.6 and fell back to a
  numba beta that fails on import.
- **Deleting a voice erases every take made with it** and cancels its waiting lines. The spec asks only about
  finished exports (HUMAN question in section 9); takes are this person's voice, so the cautious reading is to
  erase them. The project and its script stay.
- **Pronunciation changes do not mark lines as changed.** The screen says to remake lines with that word.
- **Missing styles fall back to Natural**, and the line says "No Story recording yet, so Natural is used". The take
  records the style that was asked for.
- **Lines report their last failure** (`last_error`), so "We couldn't make line 4. Your credit was returned." is
  still shown after a reload.
- **Consent words are scored on letters, not whole words** (1 minus the character error rate with spaces
  removed). Recognition joined "shoe yam" into "shuyam", and whole-word scoring refused the right speaker twice.
  Reading a different phrase still scores below 0.5.
- **Export button is not on the script page yet**: export is phase 4.
- **UI check** (headless Chrome, fake engine, a 344 word script in 26 lines, at 1440px and 360px): the voiceover was
  made and announced "Voiceover ready"; fixing line 4 with Ctrl+Enter changed only line 4's audio and kept its
  first take; the highlight followed the words in order across lines; no browser errors.
- **The take check is fairer to recognition quirks**, still counting word error as section 8 asks: a word split
  in two or two words joined ("voice overs" / "voiceovers") is a match; times written as "7:30am" or
  "7.30 a.m." and numbers split into "1" and ",200" are spelled out before comparing; and the line's
  capitalised names (Lagos, Yaba) are passed to faster-whisper as hotwords. The whole line is never passed, so the
  recogniser cannot simply "hear" what was expected.
- **Real Qwen gate on this Mac** (computer voice "Daniel" as the sample, which passed the real consent check): the
  344 word script, 26 lines, came back in about 5 minutes as 1 minute 58 seconds of speech; no line failed; average
  word error 1.4 percent; one line flagged "Give this one a listen". Fixing line 10 changed only line 10 (word
  error 0), and its word timings rise to the end of the audio. Before the fairer check, three lines were flagged
  and the average was 4.2 percent. Nobody has listened yet: HUMAN.
