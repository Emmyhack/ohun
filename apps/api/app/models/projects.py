from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.jobs import Job
from app.models.voices import Style


class ProjectCreate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    voice_id: UUID | None = None


class ProjectPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    voice_id: UUID | None = None


class Script(BaseModel):
    script: str


class SegmentPatch(BaseModel):
    text: str | None = Field(default=None, max_length=2000)
    style: Style | None = None
    pause_after_ms: int | None = Field(default=None, ge=0, le=5000)
    active_take_id: UUID | None = None


class WordTime(BaseModel):
    i: int      # index of the word in the line's text, split on spaces
    start: int  # milliseconds
    end: int


class Take(BaseModel):
    id: UUID
    text_snapshot: str
    style: Style
    duration_ms: int
    needs_review: bool
    created_at: datetime
    audio_url: str
    words: list[WordTime]


class Line(BaseModel):
    id: UUID
    position: int
    text: str
    style: Style
    style_available: bool  # False: this voice has no sample in the style, so Natural is used
    pause_after_ms: int
    is_changed: bool       # edited since its audio was made
    needs_making: bool
    active_take: Take | None
    take_count: int
    takes: list[Take]
    pending_job: Job | None
    last_error: str | None  # the newest attempt to make this line failed (credit already returned)


class ProjectSummary(BaseModel):
    id: UUID
    title: str
    voice_id: UUID | None
    voice_name: str | None
    duration_ms: int
    created_at: datetime
    updated_at: datetime


class Project(BaseModel):
    id: UUID
    title: str
    voice_id: UUID | None
    voice_name: str | None
    voice_ready: bool
    language: str
    created_at: datetime
    updated_at: datetime
    duration_ms: int
    lines: list[Line]
    lines_to_make: int
    cost_ms: int  # credit "Make voiceover" will hold; the real length is charged


class Jobs(BaseModel):
    jobs: list[Job]


class PronunciationIn(BaseModel):
    term: str = Field(min_length=1, max_length=60)
    say_as: str = Field(min_length=1, max_length=120)
    language: str = Field(default="en", pattern="^[a-z]{2,3}$")


class PronunciationPatch(BaseModel):
    term: str | None = Field(default=None, min_length=1, max_length=60)
    say_as: str | None = Field(default=None, min_length=1, max_length=120)


class Pronunciation(BaseModel):
    id: UUID
    term: str
    say_as: str
    language: str
