from uuid import UUID

from fastapi import APIRouter, Depends, Header, Response
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from app.db import connection
from app.errors import MESSAGES
from app.models.projects import (Jobs, Line, Project, ProjectCreate, ProjectPatch, ProjectSummary, Pronunciation,
                                 PronunciationIn, PronunciationPatch, Script, SegmentPatch, Take)
from app.routes.jobs import to_job
from app.routes.voices import need_key
from app.security.auth import current_user
from app.services import projects, pronunciations, queue, storage

router = APIRouter(prefix="/v1")


def to_take(t: dict) -> Take:
    return Take(**{k: t[k] for k in ("id", "text_snapshot", "style", "duration_ms", "needs_review", "created_at")},
                audio_url=storage.signed_url("GET", t["object_key"]), words=t["words"] or [])


def _last_error(job: dict | None, active: dict | None) -> str | None:
    if not job or job["status"] != "failed" or (active and active["created_at"] > job["finished_at"]):
        return None
    return MESSAGES.get(job["error_code"]) or MESSAGES["ENGINE_FAILED"]


async def full(conn: AsyncConnection, owner_id: str, p: dict) -> Project:
    voice = (await conn.execute(text(
        "select name, status::text from app.voices where id = :v and deleted_at is null"), {"v": p["voice_id"]})).first() \
        if p["voice_id"] else None
    styles = set((await conn.execute(text("select style::text from app.voice_samples where voice_id = :v"),
                                     {"v": p["voice_id"]})).scalars().all()) if voice else set()
    segs = await projects.segments(conn, p["id"])
    all_takes = await projects.takes(conn, p["id"])
    by_id = {t["id"]: t for t in all_takes}
    pending = await projects.pending_jobs(conn, p["id"])
    finished = await projects.last_finished(conn, p["id"])
    pending_full = {sid: to_job(await queue.get(conn, owner_id, j["id"])) for sid, j in pending.items()}
    lines = []
    for s in segs:
        active = by_id.get(s["active_take_id"])
        mine = [t for t in all_takes if t["segment_id"] == s["id"]]
        lines.append(Line(
            id=s["id"], position=s["position"], text=s["text"], style=s["style"],
            style_available=s["style"] in styles or not voice, pause_after_ms=s["pause_after_ms"],
            is_changed=active is not None and projects.needs_making(s, active),
            needs_making=projects.needs_making(s, active),
            active_take=to_take(active) if active else None, take_count=len(mine), takes=[to_take(t) for t in mine],
            pending_job=pending_full.get(str(s["id"])), last_error=_last_error(finished.get(str(s["id"])), active)))
    count, cost = await projects.cost_to_make(conn, owner_id, segs, by_id, pending, p["language"])
    duration = sum(ln.active_take.duration_ms + ln.pause_after_ms for ln in lines if ln.active_take)
    return Project(**{k: p[k] for k in ("id", "title", "voice_id", "language", "created_at", "updated_at")},
                   voice_name=voice.name if voice else None, voice_ready=bool(voice and voice.status == "ready"),
                   duration_ms=duration, lines=lines, lines_to_make=count, cost_ms=cost)


@router.post("/projects", response_model=Project, status_code=201)
async def create_project(body: ProjectCreate, user: str = Depends(current_user),
                         conn: AsyncConnection = Depends(connection)):
    return await full(conn, user, await projects.create(conn, user, body.title, body.voice_id))


@router.get("/projects", response_model=list[ProjectSummary])
async def list_projects(user: str = Depends(current_user), conn: AsyncConnection = Depends(connection)):
    return await projects.list_for(conn, user)


@router.get("/projects/{project_id}", response_model=Project)
async def get_project(project_id: UUID, user: str = Depends(current_user), conn: AsyncConnection = Depends(connection)):
    return await full(conn, user, await projects.get(conn, user, project_id))


@router.patch("/projects/{project_id}", response_model=Project)
async def patch_project(project_id: UUID, body: ProjectPatch, user: str = Depends(current_user),
                        conn: AsyncConnection = Depends(connection)):
    fields = body.model_dump(exclude_unset=True)
    return await full(conn, user, await projects.update(conn, user, project_id, fields))


@router.delete("/projects/{project_id}", status_code=204)
async def delete_project(project_id: UUID, user: str = Depends(current_user),
                         conn: AsyncConnection = Depends(connection)):
    await projects.delete(conn, user, project_id)
    return Response(status_code=204)


@router.put("/projects/{project_id}/script", response_model=Project)
async def put_script(project_id: UUID, body: Script, user: str = Depends(current_user),
                     conn: AsyncConnection = Depends(connection)):
    await projects.set_script(conn, user, project_id, body.script)
    return await full(conn, user, await projects.get(conn, user, project_id))


@router.post("/projects/{project_id}/generate", response_model=Jobs, status_code=202)
async def generate(project_id: UUID, user: str = Depends(current_user), conn: AsyncConnection = Depends(connection),
                   idempotency_key: str | None = Header(default=None)):
    jobs = await projects.generate(conn, user, project_id, need_key(idempotency_key))
    return JSONResponse(Jobs(jobs=[to_job(j) for j in jobs]).model_dump(mode="json"), status_code=202)


@router.patch("/segments/{segment_id}", response_model=Line)
async def patch_segment(segment_id: UUID, body: SegmentPatch, user: str = Depends(current_user),
                        conn: AsyncConnection = Depends(connection)):
    seg = await projects.update_segment(conn, user, segment_id, body.model_dump(exclude_unset=True))
    p = await full(conn, user, await projects.get(conn, user, seg["project_id"]))
    return next(ln for ln in p.lines if ln.id == segment_id)


@router.post("/segments/{segment_id}/takes", status_code=202)
async def remake(segment_id: UUID, user: str = Depends(current_user), conn: AsyncConnection = Depends(connection),
                 idempotency_key: str | None = Header(default=None)):
    job = await projects.remake(conn, user, segment_id, need_key(idempotency_key))
    return JSONResponse(to_job(job).model_dump(mode="json"), status_code=202)


@router.get("/pronunciations", response_model=list[Pronunciation])
async def list_pronunciations(user: str = Depends(current_user), conn: AsyncConnection = Depends(connection)):
    return await pronunciations.list_for(conn, user)


@router.post("/pronunciations", response_model=Pronunciation, status_code=201)
async def add_pronunciation(body: PronunciationIn, user: str = Depends(current_user),
                            conn: AsyncConnection = Depends(connection)):
    return await pronunciations.create(conn, user, body.term, body.say_as, body.language)


@router.patch("/pronunciations/{pid}", response_model=Pronunciation)
async def patch_pronunciation(pid: UUID, body: PronunciationPatch, user: str = Depends(current_user),
                              conn: AsyncConnection = Depends(connection)):
    return await pronunciations.update(conn, user, pid, body.term, body.say_as)


@router.delete("/pronunciations/{pid}", status_code=204)
async def delete_pronunciation(pid: UUID, user: str = Depends(current_user), conn: AsyncConnection = Depends(connection)):
    await pronunciations.delete(conn, user, pid)
    return Response(status_code=204)
