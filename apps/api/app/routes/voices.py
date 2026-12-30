from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Response
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncConnection

from app.db import connection
from app.errors import MESSAGES, ApiError
from app.models.voices import (AttachUpload, ConsentPhrase, Sample, StyleInfo, Style, Upload, UploadCreate, Voice,
                               VoiceCreate)
from app.routes.jobs import to_job
from app.security.auth import current_user
from app.services import storage, uploads, voices
from app.services.passages import PASSAGES, REQUIRED_STYLE, STYLES

router = APIRouter(prefix="/v1")


def need_key(key: str | None) -> str:
    if not key:
        raise ApiError("IDEMPOTENCY_KEY_REQUIRED", 400)
    return key


async def full(conn: AsyncConnection, row: dict) -> Voice:
    have = {s["style"]: s for s in await voices.samples(conn, row["id"])}
    checking = set(await voices.pending_styles(conn, row["id"]))
    styles = [StyleInfo(
        style=st, passage=PASSAGES[st], is_required=st == REQUIRED_STYLE, is_checking=st in checking,
        sample=Sample(style=st, duration_ms=have[st]["duration_ms"], audio_url=storage.signed_url("GET", have[st]["object_key"]))
        if st in have else None) for st in STYLES]
    reason = row["reject_reason"]
    return Voice(**row, reject_message=MESSAGES.get(reason) if reason else None, locked_until=await voices.locked_until(conn, row["id"]), styles=styles)


@router.post("/voices", response_model=Voice, status_code=201)
async def create_voice(body: VoiceCreate, user: str = Depends(current_user), conn: AsyncConnection = Depends(connection)):
    return await full(conn, await voices.create(conn, user, body.name.strip()))


@router.get("/voices", response_model=list[Voice])
async def list_voices(user: str = Depends(current_user), conn: AsyncConnection = Depends(connection)):
    return [await full(conn, v) for v in await voices.list_for(conn, user)]


@router.get("/voices/{voice_id}", response_model=Voice)
async def get_voice(voice_id: UUID, user: str = Depends(current_user), conn: AsyncConnection = Depends(connection)):
    return await full(conn, await voices.get(conn, user, voice_id))


@router.put("/voices/{voice_id}/samples/{style}", status_code=202)
async def attach_sample(voice_id: UUID, style: Style, body: AttachUpload, user: str = Depends(current_user),
                        conn: AsyncConnection = Depends(connection), idempotency_key: str | None = Header(default=None)):
    job = await voices.attach_sample(conn, user, voice_id, style, body.upload_id, need_key(idempotency_key))
    return JSONResponse(to_job(job).model_dump(mode="json"), status_code=202)


@router.post("/voices/{voice_id}/consent", response_model=ConsentPhrase, status_code=201)
async def start_consent(voice_id: UUID, user: str = Depends(current_user), conn: AsyncConnection = Depends(connection)):
    c = await voices.start_consent(conn, user, voice_id)
    left = int((c["expires_at"] - datetime.now(timezone.utc)).total_seconds())
    return ConsentPhrase(**c, seconds_left=max(0, left))


@router.post("/voices/{voice_id}/consent/{consent_id}/submit", status_code=202)
async def submit_consent(voice_id: UUID, consent_id: UUID, body: AttachUpload, user: str = Depends(current_user),
                         conn: AsyncConnection = Depends(connection),
                         idempotency_key: str | None = Header(default=None)):
    job = await voices.submit_consent(conn, user, voice_id, consent_id, body.upload_id, need_key(idempotency_key))
    return JSONResponse(to_job(job).model_dump(mode="json"), status_code=202)


@router.delete("/voices/{voice_id}", status_code=204)
async def delete_voice(voice_id: UUID, user: str = Depends(current_user), conn: AsyncConnection = Depends(connection)):
    await voices.delete(conn, user, voice_id)
    return Response(status_code=204)


@router.post("/uploads", response_model=Upload, status_code=201)
async def create_upload(body: UploadCreate, user: str = Depends(current_user), conn: AsyncConnection = Depends(connection)):
    up = await uploads.create(conn, user, body.purpose, body.bytes, body.content_type)
    return Upload(id=up["id"], purpose=up["purpose"], confirmed=False, put_url=storage.signed_url("PUT", up["object_key"]))


@router.post("/uploads/{upload_id}/confirm", response_model=Upload)
async def confirm_upload(upload_id: UUID, user: str = Depends(current_user), conn: AsyncConnection = Depends(connection)):
    up = await uploads.confirm(conn, user, upload_id)
    return Upload(id=up["id"], purpose=up["purpose"], confirmed=True)
