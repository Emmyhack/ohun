"""Worker tokens (section 9): one per worker, stored as a SHA-256 hash, scoped to one engine."""

import hashlib
import secrets

from fastapi import Depends, Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from app.db import connection
from app.errors import ApiError


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def issue(conn: AsyncConnection, engine: str, label: str) -> str:
    token = "wk_" + secrets.token_urlsafe(32)
    await conn.execute(text("insert into app.worker_tokens (engine, label, token_sha256) values (:e, :l, :h)"),
                       {"e": engine, "l": label, "h": hash_token(token)})
    return token


async def worker_engine(request: Request, conn: AsyncConnection = Depends(connection)) -> str:
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        raise ApiError("UNAUTHENTICATED", 401)
    row = (await conn.execute(
        text("select engine::text from app.worker_tokens where token_sha256 = :h and revoked_at is null"),
        {"h": hash_token(header[7:])},
    )).first()
    if row is None:
        raise ApiError("UNAUTHENTICATED", 401)
    return row[0]
