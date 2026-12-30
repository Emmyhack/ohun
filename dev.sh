#!/bin/sh
# One command for a laptop with no GPU: ./dev.sh
# Needs PostgreSQL 16+ running locally, uv, Node and npm. Starts the API, the web app and a fake worker.
set -e
cd "$(dirname "$0")"

if [ ! -f .env ]; then
  python3 - <<'PY'
import secrets
out = []
for line in open(".env.example").read().splitlines():
    k = line.split("=", 1)[0]
    fill = {"DATABASE_URL": "postgresql://localhost/ohun", "BETTER_AUTH_SECRET": secrets.token_urlsafe(32),
            "STORAGE_SIGNING_KEY": secrets.token_urlsafe(32)}
    out.append(f"{k}={fill[k]}" if k in fill and line.endswith("=") else line)
open(".env", "w").write("\n".join(out) + "\n")
PY
  echo "Wrote .env with fresh local secrets."
fi
[ -e apps/web/.env.local ] || ln -s ../../.env apps/web/.env.local

createdb ohun 2>/dev/null || true
(cd apps/api && uv sync -q && uv run --env-file ../../.env alembic upgrade head)
(cd apps/web && npm ci --silent && npm run -s migrate:auth)
(cd workers/common && uv sync -q)

if ! grep -q '^WORKER_TOKEN=wk_' .env; then
  TOKEN=$(cd apps/api && uv run --env-file ../../.env python -m app.cli issue-worker-token qwen local)
  sed -i.bak "s|^WORKER_TOKEN=.*|WORKER_TOKEN=$TOKEN|" .env && rm -f .env.bak
fi

trap 'kill 0' INT TERM EXIT
(cd apps/api && uv run --env-file ../../.env uvicorn app.main:app --port 8000) &
(cd apps/web && npx next dev -p 3000) &
(cd workers/common && set -a && . ../../.env && set +a && uv run python -m ohun_worker --engine qwen) &
echo "Open http://localhost:3000  (sign-in codes print in this terminal while SMTP_URL is empty)"
wait
