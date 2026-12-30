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
