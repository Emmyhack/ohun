"""Section 13: parallel requests cannot overspend; failure returns everything."""

import asyncio

from app.db import get_engine
from app.errors import ApiError
from app.services import credits, queue, storage
from tests.conftest import new_user


async def try_create(owner: str, key: str, ms: int) -> bool:
    try:
        async with get_engine().begin() as conn:
            await queue.create(conn, owner, "tts_segment", "qwen", {}, key, ms)
        return True
    except ApiError as e:
        assert e.code == "INSUFFICIENT_CREDIT"
        return False


async def test_parallel_requests_cannot_overspend():
    owner = new_user()
    async with get_engine().begin() as conn:
        await credits.grant(conn, owner, 5000)
    results = await asyncio.gather(*(try_create(owner, f"k{i}", 3000) for i in range(10)))
    assert sum(results) == 1
    async with get_engine().begin() as conn:
        assert await credits.balance(conn, owner) == 2000


async def test_failure_returns_everything():
    owner = new_user()
    async with get_engine().begin() as conn:
        await credits.grant(conn, owner, 5000)
        job, _ = await queue.create(conn, owner, "tts_segment", "qwen", {}, "k", 3000)
    async with get_engine().begin() as conn:
        claimed = await queue.claim(conn, "qwen")
        await queue.fail(conn, job["id"], claimed["lease_token"], "ENGINE_FAILED", retryable=False)
        assert await credits.balance(conn, owner) == 5000


async def test_completion_charges_the_real_length():
    owner = new_user()
    async with get_engine().begin() as conn:
        await credits.grant(conn, owner, 5000)
        job, _ = await queue.create(conn, owner, "tts_segment", "qwen", {}, "k", 3000)
    async with get_engine().begin() as conn:
        claimed = await queue.claim(conn, "qwen")
    p = storage.path_for(claimed["output"]["key"])
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"RIFF")
    async with get_engine().begin() as conn:
        assert await queue.complete(conn, job["id"], claimed["lease_token"], 1200, {})
        assert await credits.balance(conn, owner) == 5000 - 1200


async def test_settle_twice_changes_nothing():
    owner = new_user()
    async with get_engine().begin() as conn:
        await credits.grant(conn, owner, 5000)
        job, _ = await queue.create(conn, owner, "tts_segment", "qwen", {}, "k", 3000)
        await credits.settle(conn, job["id"], 0)
        await credits.settle(conn, job["id"], 0)
        assert await credits.balance(conn, owner) == 5000
