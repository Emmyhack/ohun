"""The job queue in PostgreSQL (section 6: claim query, lease rules, queue rules)."""

import json
from collections.abc import Awaitable, Callable
from pathlib import Path
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from app.errors import ApiError
from app.services import credits, storage

LEASE = "interval '90 seconds'"
RETRY_DELAYS_S = (10, 60)  # first retry after 10 seconds, later ones after 60
CLAIM_SQL = text(Path(__file__).with_name("claim.sql").read_text().replace("$1", "cast(:engine as app.engine_key)"))

# Per-kind follow-up, run inside the transaction that records the result: kind -> (on_complete, on_fail).
HOOKS: dict[str, tuple[Callable[[AsyncConnection, dict, dict], Awaitable[None]],
                       Callable[[AsyncConnection, dict, str], Awaitable[None]]]] = {}

JOB_COLUMNS = ("id, kind::text, engine::text, status::text, payload, result, error_code, attempts, "
               "max_attempts, created_at, finished_at")


def output_key(job_id: UUID, lease_token: UUID) -> str:
    """Each attempt writes to its own random name, so a late worker can never overwrite a newer result."""
    return f"jobs/{job_id}/{lease_token}.wav"


async def create(conn: AsyncConnection, owner_id: str, kind: str, engine: str, payload: dict,
                 idempotency_key: str, estimate_ms: int) -> tuple[dict, bool]:
    """Returns (job, created). The same Idempotency-Key returns the first job instead of a new one."""
    await credits.lock_owner(conn, owner_id)
    existing = (await conn.execute(text(
        f"select {JOB_COLUMNS} from app.jobs where owner_id = :o and idempotency_key = :k"
    ), {"o": owner_id, "k": idempotency_key})).mappings().first()
    if existing:
        return dict(existing), False
    job = dict((await conn.execute(text(
        "insert into app.jobs (owner_id, kind, engine, payload, idempotency_key) "
        "values (:o, cast(:kind as app.job_kind), cast(:engine as app.engine_key), cast(:p as jsonb), :k) "
        f"returning {JOB_COLUMNS}"
    ), {"o": owner_id, "kind": kind, "engine": engine, "p": _json(payload), "k": idempotency_key})).mappings().one())
    await credits.reserve(conn, owner_id, job["id"], estimate_ms)
    return job, True


async def find(conn: AsyncConnection, owner_id: str, idempotency_key: str) -> dict | None:
    row = (await conn.execute(text(f"select {JOB_COLUMNS} from app.jobs where owner_id = :o and idempotency_key = :k"),
                              {"o": owner_id, "k": idempotency_key})).mappings().first()
    return dict(row) if row else None


async def get(conn: AsyncConnection, owner_id: str, job_id: UUID) -> dict:
    row = (await conn.execute(text(f"select {JOB_COLUMNS} from app.jobs where id = :j and owner_id = :o"),
                              {"j": job_id, "o": owner_id})).mappings().first()
    if row is None:
        raise ApiError("NOT_FOUND", 404)  # someone else's id looks exactly like a missing one
    return dict(row)


async def cancel(conn: AsyncConnection, owner_id: str, job_id: UUID) -> dict:
    await get(conn, owner_id, job_id)
    row = (await conn.execute(text(
        "update app.jobs set status = 'cancelled', finished_at = now(), lease_token = null, lease_until = null "
        "where id = :j and owner_id = :o and status in ('queued', 'running') returning id"
    ), {"j": job_id, "o": owner_id})).first()
    if row is None:
        raise ApiError("CONFLICT", 409, message="This job has already finished.")
    job = await get(conn, owner_id, job_id)
    if job["kind"] in HOOKS:
        await HOOKS[job["kind"]][1](conn, {**job, "owner_id": owner_id}, "CANCELLED")
    await credits.settle(conn, job_id, used_ms=0)
    return await get(conn, owner_id, job_id)


async def claim(conn: AsyncConnection, engine: str) -> dict | None:
    row = (await conn.execute(CLAIM_SQL, {"engine": engine})).mappings().first()
    if row is None:
        return None
    job = dict(row)
    inputs = {name: storage.signed_url("GET", key) for name, key in (job["payload"].get("inputs") or {}).items()}
    out = output_key(job["id"], job["lease_token"])
    return {"id": job["id"], "kind": job["kind"], "attempt": job["attempts"], "lease_token": job["lease_token"],
            "params": job["payload"].get("params", {}), "inputs": inputs,
            "output": {"key": out, "put_url": storage.signed_url("PUT", out)}}


_HELD = "id = :j and lease_token = :t and status = 'running'"


async def heartbeat(conn: AsyncConnection, job_id: UUID, lease_token: UUID) -> bool:
    row = (await conn.execute(text(f"update app.jobs set lease_until = now() + {LEASE} where {_HELD} returning id"),
                              {"j": job_id, "t": lease_token})).first()
    return row is not None


async def complete(conn: AsyncConnection, job_id: UUID, lease_token: UUID, duration_ms: int, metadata: dict,
                   has_output: bool = True) -> bool:
    """Saves the result, runs the kind's follow-up and settles credits in one transaction. False = lease lost."""
    key = output_key(job_id, lease_token) if has_output else None
    if key and not storage.exists(key):
        raise ApiError("INVALID_REQUEST", 422, field="output", message="The output file was not uploaded.")
    result = {"object_key": key, "duration_ms": duration_ms, "metadata": metadata}
    row = (await conn.execute(text(
        "update app.jobs set status = 'succeeded', result = cast(:r as jsonb), finished_at = now(), "
        f"lease_token = null, lease_until = null where {_HELD} returning id, kind::text, owner_id, payload"
    ), {"j": job_id, "t": lease_token, "r": _json(result)})).mappings().first()
    if row is None:
        if key:
            storage.delete(key)  # the worker lost the job; its file is thrown away too
        return False
    if row["kind"] in HOOKS:
        await HOOKS[row["kind"]][0](conn, dict(row), result)
    await credits.settle(conn, job_id, used_ms=duration_ms)
    return True


async def fail(conn: AsyncConnection, job_id: UUID, lease_token: UUID, code: str, retryable: bool) -> bool:
    row = (await conn.execute(text(f"select attempts, max_attempts from app.jobs where {_HELD} for update"),
                              {"j": job_id, "t": lease_token})).first()
    if row is None:
        return False
    attempts, max_attempts = row
    if retryable and attempts < max_attempts:
        delay = RETRY_DELAYS_S[min(attempts, len(RETRY_DELAYS_S)) - 1]
        await conn.execute(text(
            "update app.jobs set status = 'queued', error_code = :c, lease_token = null, lease_until = null, "
            "run_after = now() + make_interval(secs => :d) where id = :j"
        ), {"j": job_id, "c": code, "d": delay})
    else:
        await _final_failure(conn, job_id, code)
    return True


async def _final_failure(conn: AsyncConnection, job_id: UUID, code: str) -> None:
    row = (await conn.execute(text(
        "update app.jobs set status = 'failed', error_code = :c, finished_at = now(), "
        "lease_token = null, lease_until = null where id = :j returning id, kind::text, owner_id, payload"
    ), {"j": job_id, "c": code})).mappings().one()
    if row["kind"] in HOOKS:
        await HOOKS[row["kind"]][1](conn, dict(row), code)
    await credits.settle(conn, job_id, used_ms=0)


async def sweep(conn: AsyncConnection) -> int:
    """Every minute: a job whose lease ran out with no attempts left fails as WORKER_LOST, credits returned."""
    lost = (await conn.execute(text(
        "select id from app.jobs where status = 'running' and lease_until < now() and attempts >= max_attempts "
        "for update skip locked"
    ))).scalars().all()
    for job_id in lost:
        await _final_failure(conn, job_id, "WORKER_LOST")
    return len(lost)


def _json(value: dict) -> str:
    return json.dumps(value, default=str)
