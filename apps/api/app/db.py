from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, create_async_engine

from app.config import get_settings

_engine: AsyncEngine | None = None


def get_engine() -> AsyncEngine:
    global _engine
    if _engine is None:
        _engine = create_async_engine(get_settings().async_database_url, pool_pre_ping=True)
    return _engine


async def connection() -> AsyncIterator[AsyncConnection]:
    """One transaction per request: committed on success, rolled back on error."""
    async with get_engine().begin() as conn:
        yield conn
