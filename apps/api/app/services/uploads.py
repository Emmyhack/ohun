"""Uploads (section 7): a signed link with a fixed size, type and purpose, then a server-side check."""

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from app.errors import ApiError
from app.services import storage
from app.services.audio_probe import probe

CONTENT_TYPES = {"audio/webm", "audio/ogg", "audio/mp4", "audio/wav", "audio/x-wav"}
LIMITS = {  # purpose: (max bytes, max seconds before trimming)
    "sample": (15 * 1024 * 1024, 45),
    "consent": (8 * 1024 * 1024, 40),
}
UPLOAD_HOURS = 1
COLUMNS = "id, owner_id, purpose, object_key, bytes, content_type, confirmed_at, expires_at, voice_id"


async def create(conn: AsyncConnection, owner_id: str, purpose: str, size: int, content_type: str) -> dict:
    base = content_type.split(";")[0].strip().lower()
    if purpose not in LIMITS:
        raise ApiError("INVALID_REQUEST", 422, field="purpose")
    if base not in CONTENT_TYPES:
        raise ApiError("UPLOAD_INVALID", 422, field="content_type")
    if not 0 < size <= LIMITS[purpose][0]:
        raise ApiError("UPLOAD_INVALID", 422, field="bytes", message="That recording is too large.")
    key = storage.new_key(f"uploads/{purpose}", suffix="")
    row = (await conn.execute(text(
        "insert into app.uploads (owner_id, purpose, object_key, bytes, content_type, expires_at) "
        f"values (:o, :p, :k, :b, :c, now() + interval '{UPLOAD_HOURS} hour') returning {COLUMNS}"
    ), {"o": owner_id, "p": purpose, "k": key, "b": size, "c": base})).mappings().one()
    return dict(row)


async def get(conn: AsyncConnection, owner_id: str, upload_id: UUID) -> dict:
    row = (await conn.execute(text(f"select {COLUMNS} from app.uploads where id = :u and owner_id = :o"),
                              {"u": upload_id, "o": owner_id})).mappings().first()
    if row is None:
        raise ApiError("NOT_FOUND", 404)
    return dict(row)


async def confirm(conn: AsyncConnection, owner_id: str, upload_id: UUID) -> dict:
    up = await get(conn, owner_id, upload_id)
    if up["confirmed_at"]:
        return up
    key = up["object_key"]
    bad = None
    if not storage.exists(key) or storage.size(key) != up["bytes"]:
        bad = "The upload didn't arrive complete. Try again."
    else:
        info = probe(storage.path_for(key))
        if info is None:
            bad = "That file isn't a recording we can use. Record it again."
        elif not info["duration_s"] <= LIMITS[up["purpose"]][1]:
            bad = "That recording is too long."
    if bad:
        storage.delete(key)
        await conn.execute(text("delete from app.uploads where id = :u"), {"u": upload_id})
        raise ApiError("UPLOAD_INVALID", 422, field="upload", message=bad)
    row = (await conn.execute(text(
        f"update app.uploads set confirmed_at = now() where id = :u returning {COLUMNS}"
    ), {"u": upload_id})).mappings().one()
    return dict(row)


async def take_for_voice(conn: AsyncConnection, owner_id: str, upload_id: UUID, purpose: str, voice_id: UUID) -> dict:
    """A confirmed, unexpired, unused upload of the right purpose, now tied to this voice."""
    up = await get(conn, owner_id, upload_id)
    if up["purpose"] != purpose or not up["confirmed_at"] or up["voice_id"] is not None:
        raise ApiError("UPLOAD_INVALID", 422, field="upload_id")
    row = (await conn.execute(text(
        "update app.uploads set voice_id = :v, expires_at = null where id = :u and expires_at > now() "
        f"returning {COLUMNS}"
    ), {"u": upload_id, "v": voice_id})).mappings().first()
    if row is None:
        raise ApiError("UPLOAD_INVALID", 422, field="upload_id", message="That upload has expired. Record it again.")
    return dict(row)


async def discard(conn: AsyncConnection, upload_id: UUID) -> None:
    key = (await conn.execute(text("delete from app.uploads where id = :u returning object_key"),
                              {"u": upload_id})).scalar()
    if key:
        storage.delete(key)


async def sweep_expired(conn: AsyncConnection) -> int:
    """Uploads never confirmed or never used expire after an hour; their files go with them."""
    keys = (await conn.execute(text(
        "delete from app.uploads where expires_at < now() and voice_id is null returning object_key"
    ))).scalars().all()
    for k in keys:
        storage.delete(k)
    return len(keys)
