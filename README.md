# Ohun

Voiceovers in your own voice. The full brief is [`llm.txt`](llm.txt); the design system is [`DESIGN.md`](DESIGN.md);
every change from the brief is in [`DECISIONS.md`](DECISIONS.md).

## Run it (no GPU needed)

Needs PostgreSQL 16 or newer running locally, [uv](https://docs.astral.sh/uv/), Node and npm.

    ./dev.sh

Then open http://localhost:3000. While `SMTP_URL` is empty, sign-in codes print in the terminal.
`FAKE_ENGINES=true` makes every clip a short tone, and the studio says "Test audio" at the top.

With Docker instead: `docker compose up` (see DECISIONS.md: not yet run).

## Tests

    cd apps/api && createdb ohun_test && uv run pytest

## Layout

    apps/api        FastAPI, PostgreSQL schema and job queue
    apps/web        Next.js studio, Better Auth sign-in, Booth theme (Astryx)
    workers/common  claim loop, heartbeat, file transfer, fake engine
    evals           phase 0 voice tests
