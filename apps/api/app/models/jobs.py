from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class Job(BaseModel):
    id: UUID
    kind: str
    status: Literal["queued", "running", "succeeded", "failed", "cancelled"]
    error_code: str | None
    error_message: str | None = None
    attempts: int
    created_at: datetime
    finished_at: datetime | None
    duration_ms: int | None = None
    audio_url: str | None = None


class Credits(BaseModel):
    balance_ms: int


class Lease(BaseModel):
    id: UUID
    lease_token: UUID


class Complete(Lease):
    duration_ms: int = Field(ge=0)
    metadata: dict = {}
    has_output: bool = True


class Fail(Lease):
    code: Literal["ENGINE_FAILED", "WORKER_LOST", "SAMPLE_TOO_SHORT", "SAMPLE_TOO_LONG", "SAMPLE_TOO_NOISY",
                  "SAMPLE_CLIPPED", "SAMPLE_WORDS_MISMATCH", "LANGUAGE_NOT_SUPPORTED", "UPLOAD_INVALID",
                  "INVALID_REQUEST"]
    retryable: bool


class Ack(BaseModel):
    ok: bool
