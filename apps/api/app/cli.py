"""Admin commands.

  uv run python -m app.cli issue-worker-token <engine> <label>   prints a new token once
  uv run python -m app.cli revoke-worker-tokens <engine>          rotate: revoke all, then issue new ones
"""

import asyncio
import sys

from sqlalchemy import text

from app.db import get_engine
from app.security import workers


async def main(args: list[str]) -> None:
    async with get_engine().begin() as conn:
        if args[:1] == ["issue-worker-token"] and len(args) == 3:
            print(await workers.issue(conn, args[1], args[2]))
        elif args[:1] == ["revoke-worker-tokens"] and len(args) == 2:
            n = (await conn.execute(text(
                "update app.worker_tokens set revoked_at = now() where engine = cast(:e as app.engine_key) "
                "and revoked_at is null"), {"e": args[1]})).rowcount
            print(f"revoked {n}")
        else:
            sys.exit(__doc__)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))
