"""The pronunciation list (section 2): how to say names, brands and slang."""

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

from app.errors import ApiError
from app.services.text import normalise

COLUMNS = "id, term, say_as, language"


async def as_dict(conn: AsyncConnection, owner_id: str, language: str = "en") -> dict[str, str]:
    rows = (await conn.execute(text("select term, say_as from app.pronunciations where owner_id = :o and language = :l"),
                               {"o": owner_id, "l": language})).all()
    return {r.term: r.say_as for r in rows}


async def list_for(conn: AsyncConnection, owner_id: str) -> list[dict]:
    rows = (await conn.execute(text(f"select {COLUMNS} from app.pronunciations where owner_id = :o order by lower(term)"),
                               {"o": owner_id})).mappings().all()
    return [dict(r) for r in rows]


async def create(conn: AsyncConnection, owner_id: str, term: str, say_as: str, language: str) -> dict:
    try:
        async with conn.begin_nested():
            row = (await conn.execute(text(
                f"insert into app.pronunciations (owner_id, term, say_as, language) values (:o, :t, :s, :l) "
                f"returning {COLUMNS}"
            ), {"o": owner_id, "t": normalise(term.strip()), "s": normalise(say_as.strip()), "l": language})).mappings().one()
    except IntegrityError:
        raise ApiError("CONFLICT", 409, field="term", message="That word is already on your list.") from None
    return dict(row)


async def update(conn: AsyncConnection, owner_id: str, pid: UUID, term: str | None, say_as: str | None) -> dict:
    try:
        async with conn.begin_nested():
            row = (await conn.execute(text(
                "update app.pronunciations set term = coalesce(:t, term), say_as = coalesce(:s, say_as) "
                f"where id = :i and owner_id = :o returning {COLUMNS}"
            ), {"i": pid, "o": owner_id, "t": normalise(term.strip()) if term else None,
                "s": normalise(say_as.strip()) if say_as else None})).mappings().first()
    except IntegrityError:
        raise ApiError("CONFLICT", 409, field="term", message="That word is already on your list.") from None
    if row is None:
        raise ApiError("NOT_FOUND", 404)
    return dict(row)


async def delete(conn: AsyncConnection, owner_id: str, pid: UUID) -> None:
    if (await conn.execute(text("delete from app.pronunciations where id = :i and owner_id = :o returning id"),
                           {"i": pid, "o": owner_id})).first() is None:
        raise ApiError("NOT_FOUND", 404)
