"""Credits (section 6). The balance is the sum of delta_ms and is never stored.

Every change happens inside the caller's transaction, after a per-owner advisory lock,
so two requests cannot spend the same credit.
"""

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from app.errors import ApiError


async def lock_owner(conn: AsyncConnection, owner_id: str) -> None:
    await conn.execute(text("select pg_advisory_xact_lock(hashtext('credits:' || :o))"), {"o": owner_id})


async def balance(conn: AsyncConnection, owner_id: str) -> int:
    return int((await conn.execute(
        text("select coalesce(sum(delta_ms), 0) from app.credit_ledger where owner_id = :o"), {"o": owner_id}
    )).scalar_one())


async def grant(conn: AsyncConnection, owner_id: str, ms: int, external_ref: str | None = None) -> None:
    await conn.execute(text(
        "insert into app.credit_ledger (owner_id, delta_ms, reason, external_ref) values (:o, :d, 'grant', :r)"
    ), {"o": owner_id, "d": ms, "r": external_ref})


async def reserve(conn: AsyncConnection, owner_id: str, job_id: UUID, ms: int) -> None:
    """Call with the owner lock held. Free work (ms=0) writes nothing."""
    if ms == 0:
        return
    if await balance(conn, owner_id) < ms:
        raise ApiError("INSUFFICIENT_CREDIT", 402)
    await conn.execute(text(
        "insert into app.credit_ledger (owner_id, delta_ms, reason, job_id) values (:o, :d, 'reserve', :j)"
    ), {"o": owner_id, "d": -ms, "j": job_id})


async def settle(conn: AsyncConnection, job_id: UUID, used_ms: int) -> None:
    """Write the one release row that corrects the reservation to what was really used.

    used_ms=0 returns everything (failure or cancel). Safe to call twice: the second call does nothing.
    """
    row = (await conn.execute(text(
        "select owner_id, -delta_ms from app.credit_ledger where job_id = :j and reason = 'reserve'"
    ), {"j": job_id})).first()
    if row is None:
        return
    owner_id, reserved = row
    delta = reserved - used_ms
    if delta == 0:  # used exactly what was reserved: nothing to correct
        return
    await conn.execute(text(
        "insert into app.credit_ledger (owner_id, delta_ms, reason, job_id) values (:o, :d, 'release', :j) "
        "on conflict (job_id, reason) do nothing"
    ), {"o": owner_id, "d": delta, "j": job_id})
