"""Section 13: two workers never share a job, a dead worker's job is retried, a late result is refused."""

import asyncio

from sqlalchemy import text

from app.db import get_engine
from app.services import credits, queue, storage
from tests.conftest import new_user


async def make_jobs(n: int, owner: str | None = None, estimate_ms: int = 1000) -> list:
    owner = owner or new_user()
    ids = []
    async with get_engine().begin() as conn:
        await credits.grant(conn, owner, n * estimate_ms)
        for i in range(n):
            job, _ = await queue.create(conn, owner, "tts_segment", "qwen", {"params": {}}, f"k{i}", estimate_ms)
            ids.append(job["id"])
    return ids


async def claim_one(engine: str = "qwen") -> dict | None:
    async with get_engine().begin() as conn:
        return await queue.claim(conn, engine)


def upload(job: dict) -> None:
    p = storage.path_for(job["output"]["key"])
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"RIFF")


async def test_two_workers_never_share_a_job():
    ids = await make_jobs(30)
    claimed = await asyncio.gather(*(claim_one() for _ in range(60)))
    got = [c["id"] for c in claimed if c]
    assert len(got) == 30
    assert len(set(got)) == 30
    assert set(got) == set(ids)


async def test_claim_only_takes_its_own_engine():
    await make_jobs(1)
    assert await claim_one("seedvc") is None
    assert await claim_one("qwen") is not None


async def test_dead_worker_job_is_retried_and_late_result_refused():
    [job_id] = await make_jobs(1)
    first = await claim_one()
    assert first["id"] == job_id and first["attempt"] == 1

    async with get_engine().begin() as conn:  # worker A dies: its lease runs out
        await conn.execute(text("update app.jobs set lease_until = now() - interval '1 second' where id = :j"),
                           {"j": job_id})
    second = await claim_one()
    assert second["id"] == job_id and second["attempt"] == 2
    assert second["lease_token"] != first["lease_token"]

    upload(first)
    async with get_engine().begin() as conn:  # worker A comes back late
        assert await queue.heartbeat(conn, job_id, first["lease_token"]) is False
        assert await queue.complete(conn, job_id, first["lease_token"], 900, {}) is False
        assert await queue.fail(conn, job_id, first["lease_token"], "ENGINE_FAILED", True) is False

    upload(second)
    async with get_engine().begin() as conn:
        assert await queue.heartbeat(conn, job_id, second["lease_token"]) is True
        assert await queue.complete(conn, job_id, second["lease_token"], 900, {}) is True
        status = (await conn.execute(text("select status::text from app.jobs where id = :j"), {"j": job_id})).scalar()
    assert status == "succeeded"


async def test_running_job_with_live_lease_is_not_reclaimed():
    await make_jobs(1)
    assert await claim_one() is not None
    assert await claim_one() is None


async def test_retryable_failure_waits_then_runs_again():
    [job_id] = await make_jobs(1)
    job = await claim_one()
    async with get_engine().begin() as conn:
        assert await queue.fail(conn, job_id, job["lease_token"], "ENGINE_FAILED", retryable=True)
        row = (await conn.execute(text(
            "select status::text, extract(epoch from run_after - now()) from app.jobs where id = :j"
        ), {"j": job_id})).one()
    assert row[0] == "queued" and 8 < row[1] <= 10
    assert await claim_one() is None  # not before run_after

    async with get_engine().begin() as conn:
        await conn.execute(text("update app.jobs set run_after = now() where id = :j"), {"j": job_id})
    again = await claim_one()
    async with get_engine().begin() as conn:
        await queue.fail(conn, job_id, again["lease_token"], "ENGINE_FAILED", retryable=True)
        delay = (await conn.execute(text("select extract(epoch from run_after - now()) from app.jobs where id = :j"),
                                    {"j": job_id})).scalar()
    assert 58 < delay <= 60


async def test_bad_input_fails_at_once():
    [job_id] = await make_jobs(1)
    job = await claim_one()
    async with get_engine().begin() as conn:
        await queue.fail(conn, job_id, job["lease_token"], "SAMPLE_TOO_SHORT", retryable=False)
        status = (await conn.execute(text("select status::text from app.jobs where id = :j"), {"j": job_id})).scalar()
    assert status == "failed"


async def test_sweep_marks_worker_lost_when_no_attempts_remain():
    owner = new_user()
    [job_id] = await make_jobs(1, owner=owner)
    for _ in range(3):
        job = await claim_one()
        assert job is not None
        async with get_engine().begin() as conn:
            await conn.execute(text("update app.jobs set lease_until = now() - interval '1 second' where id = :j"),
                               {"j": job_id})
    assert await claim_one() is None  # attempts used up
    async with get_engine().begin() as conn:
        assert await queue.sweep(conn) == 1
        row = (await conn.execute(text("select status::text, error_code from app.jobs where id = :j"),
                                  {"j": job_id})).one()
        bal = await credits.balance(conn, owner)
    assert tuple(row) == ("failed", "WORKER_LOST")
    assert bal == 1000  # everything returned


async def test_complete_requires_the_uploaded_file():
    [job_id] = await make_jobs(1)
    job = await claim_one()
    async with get_engine().begin() as conn:
        try:
            await queue.complete(conn, job_id, job["lease_token"], 900, {})
            raise AssertionError("complete should refuse a missing file")
        except Exception as e:
            assert getattr(e, "code", None) == "INVALID_REQUEST"
