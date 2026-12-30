"""Voices, samples, consent and deletion (sections 2, 7, 8 and 9)."""

import json
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from app.config import get_settings
from app.errors import ApiError
from app.services import credits, queue, storage, uploads
from app.services.passages import PASSAGES, REQUIRED_STYLE
from app.services.phrases import PHRASE_SECONDS, new_phrase

MAX_FAILED_CONSENTS = 3
LOCK_MINUTES = 60
VOICE_COLUMNS = "id, name, language, status::text, reject_reason, created_at"


async def create(conn: AsyncConnection, owner_id: str, name: str) -> dict:
    row = (await conn.execute(text(
        f"insert into app.voices (owner_id, name) values (:o, :n) returning {VOICE_COLUMNS}"
    ), {"o": owner_id, "n": name})).mappings().one()
    await audit(conn, owner_id, "voice.created", row["id"])
    return dict(row)


async def get(conn: AsyncConnection, owner_id: str, voice_id: UUID, lock: bool = False) -> dict:
    row = (await conn.execute(text(
        f"select {VOICE_COLUMNS} from app.voices where id = :v and owner_id = :o and deleted_at is null"
        + (" for update" if lock else "")
    ), {"v": voice_id, "o": owner_id})).mappings().first()
    if row is None:
        raise ApiError("NOT_FOUND", 404)
    return dict(row)


async def list_for(conn: AsyncConnection, owner_id: str) -> list[dict]:
    rows = (await conn.execute(text(
        f"select {VOICE_COLUMNS} from app.voices where owner_id = :o and deleted_at is null order by created_at desc"
    ), {"o": owner_id})).mappings().all()
    return [dict(r) for r in rows]


async def samples(conn: AsyncConnection, voice_id: UUID) -> list[dict]:
    rows = (await conn.execute(text(
        "select style::text, object_key, duration_ms, snr_db, created_at from app.voice_samples where voice_id = :v"
    ), {"v": voice_id})).mappings().all()
    return [dict(r) for r in rows]


async def pending_styles(conn: AsyncConnection, voice_id: UUID) -> list[str]:
    return list((await conn.execute(text(
        "select payload->'params'->>'style' from app.jobs where kind = 'voice_verify' and status in ('queued','running') "
        "and payload->>'voice_id' = :v and payload->'params'->>'step' = 'sample'"
    ), {"v": str(voice_id)})).scalars().all())


async def locked_until(conn: AsyncConnection, voice_id: UUID):
    """Three failed consent checks lock the voice for an hour (section 9)."""
    return (await conn.execute(text(
        f"select max(created_at) + interval '{LOCK_MINUTES} minutes' from ("
        "  select created_at from app.consents where voice_id = :v and passed = false "
        f"  and created_at > now() - interval '{LOCK_MINUTES} minutes' order by created_at desc"
        f") failed having count(*) >= {MAX_FAILED_CONSENTS}"
    ), {"v": voice_id})).scalar()


async def attach_sample(conn: AsyncConnection, owner_id: str, voice_id: UUID, style: str, upload_id: UUID,
                        idempotency_key: str) -> dict:
    voice = await get(conn, owner_id, voice_id, lock=True)
    if voice["status"] == "deleting":
        raise ApiError("NOT_FOUND", 404)
    existing = await _existing_job(conn, owner_id, idempotency_key)
    if existing:
        return existing
    up = await uploads.take_for_voice(conn, owner_id, upload_id, "sample", voice_id)
    job, _ = await queue.create(
        conn, owner_id, "voice_verify", "media",
        {"voice_id": str(voice_id), "upload_id": str(up["id"]), "inputs": {"source": up["object_key"]},
         "params": {"step": "sample", "style": style, "passage": PASSAGES[style]}},
        idempotency_key, estimate_ms=0)
    return job


async def start_consent(conn: AsyncConnection, owner_id: str, voice_id: UUID) -> dict:
    voice = await get(conn, owner_id, voice_id, lock=True)
    if voice["status"] in ("deleting", "verifying"):
        raise ApiError("CONFLICT", 409)
    if not any(s["style"] == REQUIRED_STYLE for s in await samples(conn, voice_id)):
        raise ApiError("VOICE_NOT_READY", 409, message="Record the natural sample first.")
    if await locked_until(conn, voice_id):
        raise ApiError("RATE_LIMITED", 429, message="Too many tries. Wait an hour, then try again.")
    row = (await conn.execute(text(
        "insert into app.consents (voice_id, owner_id, phrase, policy_version, expires_at) "
        f"values (:v, :o, :p, :pv, now() + interval '{PHRASE_SECONDS} seconds') returning id, phrase, expires_at"
    ), {"v": voice_id, "o": owner_id, "p": new_phrase(), "pv": get_settings().consent_policy_version})).mappings().one()
    return dict(row)


async def submit_consent(conn: AsyncConnection, owner_id: str, voice_id: UUID, consent_id: UUID, upload_id: UUID,
                         idempotency_key: str) -> dict:
    await get(conn, owner_id, voice_id, lock=True)
    existing = await _existing_job(conn, owner_id, idempotency_key)
    if existing:
        return existing
    consent = (await conn.execute(text(
        "select id, phrase, object_key, expires_at < now() as expired from app.consents "
        "where id = :c and voice_id = :v and owner_id = :o and revoked_at is null for update"
    ), {"c": consent_id, "v": voice_id, "o": owner_id})).mappings().first()
    if consent is None:
        raise ApiError("NOT_FOUND", 404)
    if consent["object_key"] is not None:  # a phrase works once
        raise ApiError("CONSENT_EXPIRED", 410)
    if consent["expired"]:
        await conn.execute(text("update app.consents set passed = false where id = :c and passed is null"),
                           {"c": consent_id})
        raise ApiError("CONSENT_EXPIRED", 410)
    natural = (await conn.execute(text(
        "select object_key from app.voice_samples where voice_id = :v and style = 'natural'"), {"v": voice_id})).scalar()
    if natural is None:
        raise ApiError("VOICE_NOT_READY", 409)
    up = await uploads.take_for_voice(conn, owner_id, upload_id, "consent", voice_id)
    await conn.execute(text("update app.consents set object_key = :k where id = :c"),
                       {"k": up["object_key"], "c": consent_id})
    await conn.execute(text("update app.voices set status = 'verifying', reject_reason = null where id = :v"),
                       {"v": voice_id})
    job, _ = await queue.create(
        conn, owner_id, "voice_verify", "media",
        {"voice_id": str(voice_id), "consent_id": str(consent_id),
         "inputs": {"source": up["object_key"], "natural": natural},
         "params": {"step": "consent", "phrase": consent["phrase"]}},
        idempotency_key, estimate_ms=0)
    return job


async def delete(conn: AsyncConnection, owner_id: str, voice_id: UUID) -> None:
    """Revoke and erase: every sample, upload and consent recording goes now (section 9 allows up to 24 hours).

    The consent record stays, without its audio. Jobs still waiting for this voice are cancelled.
    """
    await get(conn, owner_id, voice_id, lock=True)
    await conn.execute(text("update app.voices set status = 'deleting' where id = :v"), {"v": voice_id})
    pending = (await conn.execute(text(
        "update app.jobs set status = 'cancelled', finished_at = now(), lease_token = null, lease_until = null "
        "where owner_id = :o and payload->>'voice_id' = :v and status in ('queued','running') returning id"
    ), {"o": owner_id, "v": str(voice_id)})).scalars().all()
    for job_id in pending:
        await credits.settle(conn, job_id, used_ms=0)
    # Takes made with this voice go too: they are this person's voice (DECISIONS.md, phase 3).
    take_keys = (await conn.execute(text(
        "delete from app.takes t using app.jobs j where j.id = t.job_id and j.payload->>'voice_id' = :v "
        "returning t.object_key"
    ), {"v": str(voice_id)})).scalars().all()
    for key in take_keys:
        storage.delete(key)
    keys = set((await conn.execute(text(
        "select object_key from app.voice_samples where voice_id = :v "
        "union select object_key from app.uploads where voice_id = :v "
        "union select object_key from app.consents where voice_id = :v and object_key is not null"
    ), {"v": voice_id})).scalars().all())
    for key in keys:
        storage.delete(key)
    await conn.execute(text("delete from app.voice_samples where voice_id = :v"), {"v": voice_id})
    await conn.execute(text("delete from app.uploads where voice_id = :v"), {"v": voice_id})
    await conn.execute(text("update app.consents set object_key = null, revoked_at = coalesce(revoked_at, now()) "
                            "where voice_id = :v"), {"v": voice_id})
    await conn.execute(text("update app.voices set deleted_at = now() where id = :v"), {"v": voice_id})
    await audit(conn, owner_id, "voice.deleted", voice_id, {"files_erased": len(keys) + len(take_keys)})


# Called by the queue, inside the same transaction that records the result (section 6).

async def on_verify_complete(conn: AsyncConnection, job: dict, result: dict) -> None:
    params, meta = job["payload"]["params"], result.get("metadata", {})
    voice_id = UUID(job["payload"]["voice_id"])
    alive = (await conn.execute(text(
        "select 1 from app.voices where id = :v and deleted_at is null and status <> 'deleting' for update"),
        {"v": voice_id})).first()
    if params["step"] == "sample":
        await uploads.discard(conn, UUID(job["payload"]["upload_id"]))  # only the cleaned clip is kept
        if not alive:
            storage.delete(result["object_key"])
            return
        old = (await conn.execute(text(
            "select object_key from app.voice_samples where voice_id = :v and style = cast(:s as app.style_key)"),
            {"v": voice_id, "s": params["style"]})).scalar()
        await conn.execute(text(
            "insert into app.voice_samples (voice_id, style, object_key, transcript, duration_ms, snr_db) "
            "values (:v, cast(:s as app.style_key), :k, :t, :d, :snr) on conflict (voice_id, style) do update "
            "set object_key = excluded.object_key, transcript = excluded.transcript, "
            "duration_ms = excluded.duration_ms, snr_db = excluded.snr_db, created_at = now()"
        ), {"v": voice_id, "s": params["style"], "k": result["object_key"], "t": params["passage"],
            "d": result["duration_ms"], "snr": meta.get("snr_db")})
        if old and old != result["object_key"]:
            storage.delete(old)
        if params["style"] == REQUIRED_STYLE:  # a new natural sample needs consent again
            await conn.execute(text(
                "update app.voices set status = 'draft' where id = :v and status = 'ready'"), {"v": voice_id})
        return
    # consent
    s = get_settings()
    words, speaker = float(meta["transcript_score"]), float(meta["speaker_score"])
    passed = words >= s.consent_words_min_score and speaker >= s.consent_speaker_threshold
    reason = None if passed else ("CONSENT_WORDS_MISMATCH" if words < s.consent_words_min_score
                                  else "CONSENT_VOICE_MISMATCH")
    await conn.execute(text(
        "update app.consents set transcript_score = :w, speaker_score = :sp, passed = :p where id = :c"
    ), {"w": words, "sp": speaker, "p": passed, "c": UUID(job["payload"]["consent_id"])})
    if alive:
        await conn.execute(text(
            "update app.voices set status = cast(:st as app.voice_status), reject_reason = :r where id = :v"
        ), {"st": "ready" if passed else "rejected", "r": reason, "v": voice_id})
    await audit(conn, job["owner_id"], "consent.passed" if passed else "consent.failed", voice_id,
                {"words": round(words, 3), "speaker": round(speaker, 3), "policy": s.consent_policy_version})


async def on_verify_failed(conn: AsyncConnection, job: dict, code: str) -> None:
    params = job["payload"]["params"]
    voice_id = UUID(job["payload"]["voice_id"])
    if params["step"] == "sample":
        await uploads.discard(conn, UUID(job["payload"]["upload_id"]))
        return
    await conn.execute(text("update app.consents set passed = false where id = :c and passed is null"),
                       {"c": UUID(job["payload"]["consent_id"])})
    await conn.execute(text(
        "update app.voices set status = 'rejected', reject_reason = :r where id = :v and status = 'verifying'"
    ), {"r": code, "v": voice_id})


async def _existing_job(conn: AsyncConnection, owner_id: str, key: str) -> dict | None:
    row = (await conn.execute(text(f"select {queue.JOB_COLUMNS} from app.jobs where owner_id = :o and "
                                   "idempotency_key = :k"), {"o": owner_id, "k": key})).mappings().first()
    return dict(row) if row else None


async def audit(conn: AsyncConnection, actor: str, action: str, subject: UUID, meta: dict | None = None) -> None:
    await conn.execute(text(
        "insert into app.audit_log (actor_id, action, subject_id, meta) values (:a, :ac, :s, cast(:m as jsonb))"
    ), {"a": actor, "ac": action, "s": subject, "m": json.dumps(meta or {})})


queue.HOOKS["voice_verify"] = (on_verify_complete, on_verify_failed)
