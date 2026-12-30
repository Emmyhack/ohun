from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncConnection

from app.db import connection
from app.errors import MESSAGES
from app.models.jobs import Credits, Job
from app.security.auth import current_user
from app.services import credits, queue, storage

router = APIRouter(prefix="/v1")


def to_job(row: dict) -> Job:
    result = row.get("result") or {}
    audio = storage.signed_url("GET", result["object_key"]) if row["status"] == "succeeded" and result else None
    return Job(**{k: row[k] for k in Job.model_fields if k in row}, duration_ms=result.get("duration_ms"),
               audio_url=audio, error_message=MESSAGES.get(row["error_code"]) if row.get("error_code") else None)


@router.get("/jobs/{job_id}", response_model=Job)
async def get_job(job_id: UUID, user: str = Depends(current_user), conn: AsyncConnection = Depends(connection)):
    return to_job(await queue.get(conn, user, job_id))


@router.post("/jobs/{job_id}/cancel", response_model=Job)
async def cancel_job(job_id: UUID, user: str = Depends(current_user), conn: AsyncConnection = Depends(connection)):
    return to_job(await queue.cancel(conn, user, job_id))


@router.get("/credits", response_model=Credits)
async def get_credits(user: str = Depends(current_user), conn: AsyncConnection = Depends(connection)):
    return Credits(balance_ms=await credits.balance(conn, user))
