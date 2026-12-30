"""Worker-only routes (section 7). Blocked at the public edge; a worker token is required here too."""

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncConnection

from app.db import connection
from app.models.jobs import Ack, Complete, Fail, Lease
from app.security.workers import worker_engine
from app.services import queue

router = APIRouter(prefix="/internal/jobs")


@router.post("/claim")
async def claim(engine: str = Depends(worker_engine), conn: AsyncConnection = Depends(connection)):
    job = await queue.claim(conn, engine)
    return job if job else Response(status_code=204)


@router.post("/heartbeat", response_model=Ack)
async def heartbeat(body: Lease, _: str = Depends(worker_engine), conn: AsyncConnection = Depends(connection)):
    return Ack(ok=await queue.heartbeat(conn, body.id, body.lease_token))


@router.post("/complete", response_model=Ack)
async def complete(body: Complete, _: str = Depends(worker_engine), conn: AsyncConnection = Depends(connection)):
    return Ack(ok=await queue.complete(conn, body.id, body.lease_token, body.duration_ms, body.metadata,
                                       body.has_output))


@router.post("/fail", response_model=Ack)
async def fail(body: Fail, _: str = Depends(worker_engine), conn: AsyncConnection = Depends(connection)):
    return Ack(ok=await queue.fail(conn, body.id, body.lease_token, body.code, body.retryable))
