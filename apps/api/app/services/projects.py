"""Projects, lines and takes (sections 2, 7 and 8).

A line ("segment" in the database, never on screen) keeps every take. The newest finished take becomes active,
so an edited line keeps its old audio playable until the new take is ready.
"""

import difflib
import secrets
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from app.errors import ApiError
from app.services import pronunciations, queue, storage
from app.services.passages import REQUIRED_STYLE
from app.services.text import MAX_LINE, LineTooLong, normalise, prepare_line, split_script

MAX_SCRIPT_CHARS = 100_000
MAX_LINES = 1000
PROJECT_COLUMNS = "p.id, p.title, p.voice_id, p.language, p.engine::text, p.created_at, p.updated_at"
LANGUAGE_NAMES = {"en": "English"}


def estimate_ms(words: int) -> int:
    """Credit held while a line is made: about 0.45 s a word. The real length is charged when it finishes."""
    return max(1500, 450 * words)


# ---------- projects ----------

async def _voice_for(conn: AsyncConnection, owner_id: str, voice_id: UUID | None) -> None:
    if voice_id is None:
        return
    ok = (await conn.execute(text("select 1 from app.voices where id = :v and owner_id = :o and deleted_at is null"),
                             {"v": voice_id, "o": owner_id})).first()
    if not ok:
        raise ApiError("NOT_FOUND", 404, field="voice_id")


async def create(conn: AsyncConnection, owner_id: str, title: str | None, voice_id: UUID | None) -> dict:
    await _voice_for(conn, owner_id, voice_id)
    row = (await conn.execute(text(
        "insert into app.projects as p (owner_id, title, voice_id) values (:o, coalesce(:t, 'Untitled voiceover'), :v) "
        f"returning {PROJECT_COLUMNS}"
    ), {"o": owner_id, "t": title, "v": voice_id})).mappings().one()
    return dict(row)


async def get(conn: AsyncConnection, owner_id: str, project_id: UUID, lock: bool = False) -> dict:
    row = (await conn.execute(text(
        f"select {PROJECT_COLUMNS} from app.projects p where p.id = :p and p.owner_id = :o"
        + (" for update" if lock else "")
    ), {"p": project_id, "o": owner_id})).mappings().first()
    if row is None:
        raise ApiError("NOT_FOUND", 404)
    return dict(row)


async def list_for(conn: AsyncConnection, owner_id: str) -> list[dict]:
    rows = (await conn.execute(text(
        f"select {PROJECT_COLUMNS}, v.name as voice_name, "
        "  (select coalesce(sum(t.duration_ms + s.pause_after_ms), 0) from app.segments s "
        "   join app.takes t on t.id = s.active_take_id where s.project_id = p.id) as duration_ms "
        "from app.projects p left join app.voices v on v.id = p.voice_id and v.deleted_at is null "
        "where p.owner_id = :o order by p.updated_at desc"
    ), {"o": owner_id})).mappings().all()
    return [dict(r) for r in rows]


async def update(conn: AsyncConnection, owner_id: str, project_id: UUID, fields: dict) -> dict:
    await get(conn, owner_id, project_id, lock=True)
    if "voice_id" in fields:
        await _voice_for(conn, owner_id, fields["voice_id"])
    sets = ", ".join(f"{k} = :{k}" for k in fields if k in ("title", "voice_id"))
    if sets:
        await conn.execute(text(f"update app.projects set {sets}, updated_at = now() where id = :p"),
                           {**fields, "p": project_id})
    return await get(conn, owner_id, project_id)


async def touch(conn: AsyncConnection, project_id: UUID) -> None:
    await conn.execute(text("update app.projects set updated_at = now() where id = :p"), {"p": project_id})


async def delete(conn: AsyncConnection, owner_id: str, project_id: UUID) -> None:
    await get(conn, owner_id, project_id, lock=True)
    await _cancel_jobs(conn, owner_id, "payload->>'project_id' = :x", str(project_id))
    keys = (await conn.execute(text(
        "select t.object_key from app.takes t join app.segments s on s.id = t.segment_id where s.project_id = :p"
    ), {"p": project_id})).scalars().all()
    await conn.execute(text("delete from app.projects where id = :p"), {"p": project_id})
    for k in keys:
        storage.delete(k)


async def _cancel_jobs(conn: AsyncConnection, owner_id: str, where: str, value: str) -> None:
    from app.services import credits
    ids = (await conn.execute(text(
        "update app.jobs set status = 'cancelled', finished_at = now(), lease_token = null, lease_until = null "
        f"where owner_id = :o and kind = 'tts_segment' and status in ('queued','running') and {where} returning id"
    ), {"o": owner_id, "x": value})).scalars().all()
    for job_id in ids:
        await credits.settle(conn, job_id, used_ms=0)


# ---------- lines ----------

async def segments(conn: AsyncConnection, project_id: UUID) -> list[dict]:
    rows = (await conn.execute(text(
        "select id, position, text, style::text, pause_after_ms, active_take_id from app.segments "
        "where project_id = :p order by position"
    ), {"p": project_id})).mappings().all()
    return [dict(r) for r in rows]


async def takes(conn: AsyncConnection, project_id: UUID) -> list[dict]:
    rows = (await conn.execute(text(
        "select t.id, t.segment_id, t.text_snapshot, t.style::text, t.object_key, t.duration_ms, t.words, "
        "t.word_error_rate, t.needs_review, t.created_at from app.takes t "
        "join app.segments s on s.id = t.segment_id where s.project_id = :p order by t.created_at desc"
    ), {"p": project_id})).mappings().all()
    return [dict(r) for r in rows]


async def pending_jobs(conn: AsyncConnection, project_id: UUID) -> dict[str, dict]:
    rows = (await conn.execute(text(
        "select id, status::text, payload->>'segment_id' as segment_id from app.jobs where kind = 'tts_segment' "
        "and status in ('queued','running') and payload->>'project_id' = :p"
    ), {"p": str(project_id)})).mappings().all()
    return {r["segment_id"]: dict(r) for r in rows}


async def last_finished(conn: AsyncConnection, project_id: UUID) -> dict[str, dict]:
    rows = (await conn.execute(text(
        "select distinct on (payload->>'segment_id') payload->>'segment_id' as segment_id, status::text, error_code, "
        "finished_at from app.jobs where kind = 'tts_segment' and payload->>'project_id' = :p "
        "and status in ('succeeded','failed') order by payload->>'segment_id', finished_at desc"
    ), {"p": str(project_id)})).mappings().all()
    return {r["segment_id"]: dict(r) for r in rows}


async def set_script(conn: AsyncConnection, owner_id: str, project_id: UUID, script: str) -> None:
    """Full text in, lines out. Unchanged lines keep their takes; an edited line keeps its takes too."""
    await get(conn, owner_id, project_id, lock=True)
    if len(script) > MAX_SCRIPT_CHARS:
        raise ApiError("INVALID_REQUEST", 422, field="script", message="This script is too long for one project.")
    try:
        lines = split_script(script)
    except LineTooLong:
        raise ApiError("LINE_TOO_LONG", 422, field="script") from None
    if len(lines) > MAX_LINES:
        raise ApiError("INVALID_REQUEST", 422, field="script", message="This script is too long for one project.")
    old = await segments(conn, project_id)
    plan: list[tuple[str, dict | None, str]] = []  # (action, old segment, new text)
    matcher = difflib.SequenceMatcher(a=[s["text"] for s in old], b=lines, autojunk=False)
    for op, a1, a2, b1, b2 in matcher.get_opcodes():
        if op == "equal":
            plan += [("keep", old[a1 + k], lines[b1 + k]) for k in range(a2 - a1)]
            continue
        olds, news = old[a1:a2], lines[b1:b2]
        paired = min(len(olds), len(news)) if op == "replace" else 0
        plan += [("edit", olds[k], news[k]) for k in range(paired)]
        plan += [("new", None, t) for t in news[paired:]]
        plan += [("drop", s, "") for s in olds[paired:]]

    dropped = [s for action, s, _ in plan if action == "drop"]
    for s in dropped:
        await _drop_segment(conn, owner_id, s["id"])
    position = 0
    for action, seg, line in plan:
        if action == "drop":
            continue
        if action == "new":
            await conn.execute(text("insert into app.segments (project_id, position, text) values (:p, :n, :t)"),
                               {"p": project_id, "n": position, "t": line})
        else:
            await conn.execute(text("update app.segments set position = :n, text = :t where id = :s"),
                               {"n": position, "t": line, "s": seg["id"]})
        position += 1
    await touch(conn, project_id)


async def _drop_segment(conn: AsyncConnection, owner_id: str, segment_id: UUID) -> None:
    await _cancel_jobs(conn, owner_id, "payload->>'segment_id' = :x", str(segment_id))
    keys = (await conn.execute(text("select object_key from app.takes where segment_id = :s"),
                               {"s": segment_id})).scalars().all()
    await conn.execute(text("update app.segments set active_take_id = null where id = :s"), {"s": segment_id})
    await conn.execute(text("delete from app.segments where id = :s"), {"s": segment_id})
    for k in keys:
        storage.delete(k)


async def segment_for(conn: AsyncConnection, owner_id: str, segment_id: UUID) -> dict:
    row = (await conn.execute(text(
        "select s.id, s.project_id, s.position, s.text, s.style::text, s.pause_after_ms, s.active_take_id "
        "from app.segments s join app.projects p on p.id = s.project_id where s.id = :s and p.owner_id = :o "
        "for update of s"
    ), {"s": segment_id, "o": owner_id})).mappings().first()
    if row is None:
        raise ApiError("NOT_FOUND", 404)
    return dict(row)


async def update_segment(conn: AsyncConnection, owner_id: str, segment_id: UUID, fields: dict) -> dict:
    seg = await segment_for(conn, owner_id, segment_id)
    values: dict = {}
    if "text" in fields:
        t = " ".join(normalise(fields["text"]).split())
        if not t:
            raise ApiError("INVALID_REQUEST", 422, field="text", message="A line needs some words.")
        if len(t) > MAX_LINE:
            raise ApiError("LINE_TOO_LONG", 422, field="text")
        values["text"] = t
    if "style" in fields:
        values["style"] = fields["style"]
    if "pause_after_ms" in fields:
        values["pause_after_ms"] = fields["pause_after_ms"]
    if "active_take_id" in fields:
        ok = (await conn.execute(text("select 1 from app.takes where id = :t and segment_id = :s"),
                                 {"t": fields["active_take_id"], "s": segment_id})).first()
        if not ok:
            raise ApiError("NOT_FOUND", 404, field="active_take_id")
        values["active_take_id"] = fields["active_take_id"]
    if values:
        sets = ", ".join(f"{k} = cast(:{k} as app.style_key)" if k == "style" else f"{k} = :{k}" for k in values)
        await conn.execute(text(f"update app.segments set {sets} where id = :s"), {**values, "s": segment_id})
        await touch(conn, seg["project_id"])
    return await segment_for(conn, owner_id, segment_id)


# ---------- making takes ----------

async def _ready_voice(conn: AsyncConnection, owner_id: str, project: dict) -> dict[str, dict]:
    """The voice's samples by style. Only the owner's own voice that has passed consent (section 2)."""
    if project["voice_id"] is None:
        raise ApiError("VOICE_NOT_READY", 409, field="voice_id", message="Choose a voice first.")
    ok = (await conn.execute(text(
        "select 1 from app.voices where id = :v and owner_id = :o and status = 'ready' and deleted_at is null"
    ), {"v": project["voice_id"], "o": owner_id})).first()
    if not ok:
        raise ApiError("VOICE_NOT_READY", 409, field="voice_id")
    rows = (await conn.execute(text(
        "select style::text, object_key, transcript from app.voice_samples where voice_id = :v"
    ), {"v": project["voice_id"]})).mappings().all()
    return {r["style"]: dict(r) for r in rows}


def needs_making(seg: dict, active: dict | None) -> bool:
    return active is None or active["text_snapshot"] != seg["text"] or active["style"] != seg["style"]


async def make_take(conn: AsyncConnection, owner_id: str, project: dict, seg: dict, samples: dict[str, dict],
                    prons: dict[str, str], idempotency_key: str) -> dict:
    sample_style = seg["style"] if seg["style"] in samples else REQUIRED_STYLE  # missing style -> natural
    sample = samples[sample_style]
    prepared = prepare_line(seg["text"], prons)
    payload = {
        "project_id": str(project["id"]), "segment_id": str(seg["id"]), "voice_id": str(project["voice_id"]),
        "text_snapshot": seg["text"], "style": seg["style"], "source": prepared.source,
        "inputs": {"sample": sample["object_key"]},
        "params": {"text": prepared.text, "ref_text": sample["transcript"], "sample_id": sample["object_key"],
                   "language": LANGUAGE_NAMES.get(project["language"], "English"), "style_used": sample_style,
                   "seed": secrets.randbelow(2**31)},
    }
    job, _ = await queue.create(conn, owner_id, "tts_segment", project["engine"], payload, idempotency_key,
                                estimate_ms(len(prepared.words)))
    return job


async def remake(conn: AsyncConnection, owner_id: str, segment_id: UUID, idempotency_key: str) -> dict:
    seg = await segment_for(conn, owner_id, segment_id)
    project = await get(conn, owner_id, seg["project_id"], lock=True)
    existing = await queue.find(conn, owner_id, idempotency_key)
    if existing:
        return existing
    samples = await _ready_voice(conn, owner_id, project)
    return await make_take(conn, owner_id, project, seg, samples,
                           await pronunciations.as_dict(conn, owner_id, project["language"]), idempotency_key)


async def generate(conn: AsyncConnection, owner_id: str, project_id: UUID, idempotency_key: str) -> list[dict]:
    """Queue every line whose text or style no longer matches its active take. All or nothing on credit."""
    project = await get(conn, owner_id, project_id, lock=True)
    earlier = (await conn.execute(text(
        f"select {queue.JOB_COLUMNS} from app.jobs where owner_id = :o and starts_with(idempotency_key, :k)"
    ), {"o": owner_id, "k": f"{idempotency_key}:"})).mappings().all()
    if earlier:  # the same request again: the same jobs
        return [dict(j) for j in earlier]
    segs = await segments(conn, project_id)
    actives = {t["id"]: t for t in await takes(conn, project_id)}
    pending = await pending_jobs(conn, project_id)
    todo = [s for s in segs if needs_making(s, actives.get(s["active_take_id"])) and str(s["id"]) not in pending]
    if not todo:
        return []
    samples = await _ready_voice(conn, owner_id, project)
    prons = await pronunciations.as_dict(conn, owner_id, project["language"])
    return [await make_take(conn, owner_id, project, s, samples, prons, f"{idempotency_key}:{s['id']}") for s in todo]


async def cost_to_make(conn: AsyncConnection, owner_id: str, segs: list[dict], actives: dict, pending: dict,
                       language: str) -> tuple[int, int]:
    prons = await pronunciations.as_dict(conn, owner_id, language)
    todo = [s for s in segs if needs_making(s, actives.get(s["active_take_id"])) and str(s["id"]) not in pending]
    return len(todo), sum(estimate_ms(len(prepare_line(s["text"], prons).words)) for s in todo)


# ---------- the queue's follow-up, in the transaction that records the result ----------

def user_word_timings(source: list[int], spoken: list[dict]) -> list[dict]:
    """Spoken-word timings -> one entry per user word: {"i", "start", "end"} in milliseconds."""
    out: dict[int, dict] = {}
    for idx, t in zip(source, spoken):
        if t.get("start_ms") is None:
            continue
        e = out.setdefault(idx, {"i": idx, "start": t["start_ms"], "end": t["end_ms"]})
        e["start"], e["end"] = min(e["start"], t["start_ms"]), max(e["end"], t["end_ms"])
    return [out[i] for i in sorted(out)]


async def on_take_complete(conn: AsyncConnection, job: dict, result: dict) -> None:
    p, meta = job["payload"], result.get("metadata", {})
    if "segment_id" not in p:  # a test clip (/v1/dev/fake-jobs), not a line
        return
    seg = (await conn.execute(text("select id, project_id from app.segments where id = :s for update"),
                              {"s": UUID(p["segment_id"])})).first()
    if seg is None:  # the line was removed while it was being made
        storage.delete(result["object_key"])
        return
    words = user_word_timings(p["source"], meta.get("words") or [])
    take_id = (await conn.execute(text(
        "insert into app.takes (segment_id, job_id, text_snapshot, style, seed, object_key, duration_ms, words, "
        "word_error_rate, needs_review) values (:s, :j, :t, cast(:st as app.style_key), :seed, :k, :d, "
        "cast(:w as jsonb), :wer, :nr) returning id"
    ), {"s": seg.id, "j": job["id"], "t": p["text_snapshot"], "st": p["style"],
        "seed": meta.get("seed", p["params"]["seed"]), "k": result["object_key"], "d": result["duration_ms"],
        "w": queue._json(words), "wer": meta.get("wer"), "nr": bool(meta.get("needs_review", False))})).scalar()
    await conn.execute(text("update app.segments set active_take_id = :t where id = :s"), {"t": take_id, "s": seg.id})
    await touch(conn, seg.project_id)


async def on_take_failed(conn: AsyncConnection, job: dict, code: str) -> None:
    pass  # the queue returns the credit; the line keeps its last take


queue.HOOKS["tts_segment"] = (on_take_complete, on_take_failed)
