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
