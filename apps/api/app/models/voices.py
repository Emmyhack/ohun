from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

Style = Literal["natural", "calm", "excited", "story", "sales", "serious"]


class VoiceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=60)


class Sample(BaseModel):
    style: Style
    duration_ms: int
    audio_url: str


class StyleInfo(BaseModel):
    style: Style
    passage: str
    is_required: bool
    sample: Sample | None
    is_checking: bool


class Voice(BaseModel):
    id: UUID
    name: str
    status: Literal["draft", "verifying", "ready", "rejected", "deleting"]
    reject_reason: str | None
    reject_message: str | None = None
    created_at: datetime
    locked_until: datetime | None
    styles: list[StyleInfo]


class UploadCreate(BaseModel):
    purpose: Literal["sample", "consent"]
    bytes: int = Field(gt=0)
    content_type: str = Field(max_length=100)


class Upload(BaseModel):
    id: UUID
    purpose: str
    confirmed: bool
    put_url: str | None = None


class AttachUpload(BaseModel):
    upload_id: UUID


class ConsentPhrase(BaseModel):
    id: UUID
    phrase: str
    expires_at: datetime
    seconds_left: int
