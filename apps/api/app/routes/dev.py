"""Phase 1 only, and only with FAKE_ENGINES=true: start a fake job without a voice.

Every endpoint in section 7 that starts work needs a voice, and voices arrive in phase 2. This route
exists so the phase 1 gate ("a signed in user starts a fake job") can be met. It is removed when
POST /segments/{id}/takes lands in phase 3. See DECISIONS.md.
"""

from fastapi import APIRouter, Depends, Header
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from app.db import connection
from app.errors import ApiError
from app.routes.jobs import to_job
from app.security.auth import current_user
from app.services import credits, queue

router = APIRouter(prefix="/v1/dev")

FAKE_JOB_ESTIMATE_MS = 3000
TEST_GRANT_MS = 10 * 60 * 1000


@router.post("/fake-jobs", status_code=202)
async def start_fake_job(user: str = Depends(current_user), conn: AsyncConnection = Depends(connection),
                         idempotency_key: str | None = Header(default=None)):
    if not idempotency_key:
        raise ApiError("IDEMPOTENCY_KEY_REQUIRED", 400)
    await credits.lock_owner(conn, user)
    granted = (await conn.execute(text(
        "select 1 from app.credit_ledger where owner_id = :o and external_ref = :r"
    ), {"o": user, "r": f"test-grant:{user}"})).first()
    if not granted:  # test credit, so the credit rules run for real even before payments exist
        await credits.grant(conn, user, TEST_GRANT_MS, external_ref=f"test-grant:{user}")
    job, created = await queue.create(conn, user, kind="tts_segment", engine="qwen",
                                      payload={"params": {"fake": True}}, idempotency_key=idempotency_key,
                                      estimate_ms=FAKE_JOB_ESTIMATE_MS)
    return JSONResponse(to_job(job).model_dump(mode="json"), status_code=202)
