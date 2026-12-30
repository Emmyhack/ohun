import os
import subprocess
import tempfile
import time
import uuid

os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "postgresql://localhost/ohun_test")
os.environ["STORAGE_DIR"] = tempfile.mkdtemp(prefix="ohun-bucket-")
os.environ["APP_URL"] = "http://web.test"
os.environ["API_URL"] = "http://api.test"
os.environ["FAKE_ENGINES"] = "true"
os.environ["ENVIRONMENT"] = "test"

import httpx  # noqa: E402
import jwt  # noqa: E402
import pytest  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.db import get_engine  # noqa: E402
from app.main import app  # noqa: E402
from app.security import auth, workers  # noqa: E402

_KEY = Ed25519PrivateKey.generate()
_KID = "test-key"


def _reset_database() -> None:
    url = os.environ["DATABASE_URL"]
    subprocess.run(["psql", url, "-q", "-c", "drop schema if exists app cascade; drop table if exists alembic_version"],
                   check=True, capture_output=True)
    subprocess.run(["uv", "run", "alembic", "upgrade", "head"], check=True, capture_output=True,
                   cwd=os.path.dirname(os.path.dirname(__file__)))


_reset_database()
jwk = jwt.algorithms.OKPAlgorithm.to_jwk(_KEY.public_key(), as_dict=True)
auth.keyset.set({"keys": [{**jwk, "kid": _KID, "alg": "EdDSA"}]})


def token_for(user: str, **overrides) -> str:
    now = int(time.time())
    claims = {"sub": user, "iss": "http://web.test", "aud": "http://web.test", "iat": now, "exp": now + 900}
    claims.update(overrides)
    return jwt.encode(claims, _KEY, algorithm="EdDSA", headers={"kid": _KID})


@pytest.fixture(autouse=True)
async def clean():
    async with get_engine().begin() as conn:
        await conn.execute(text("truncate app.credit_ledger, app.jobs, app.worker_tokens, app.audit_log, "
                                "app.voice_samples, app.consents, app.uploads, app.voices, app.takes, app.segments, app.projects, "
                                "app.pronunciations cascade"))
    import shutil
    shutil.rmtree(os.environ["STORAGE_DIR"], ignore_errors=True)  # each test starts with an empty bucket
    yield


@pytest.fixture
async def client():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://api.test") as c:
        yield c


def user_headers(user: str, idempotency_key: str | None = None) -> dict:
    h = {"authorization": f"Bearer {token_for(user)}"}
    if idempotency_key:
        h["idempotency-key"] = idempotency_key
    return h


@pytest.fixture
async def worker():
    async with get_engine().begin() as conn:
        tok = await workers.issue(conn, "qwen", "test")
    return {"authorization": f"Bearer {tok}"}


def new_user() -> str:
    return f"user_{uuid.uuid4().hex[:8]}"
