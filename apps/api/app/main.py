import asyncio
import contextlib
import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app import errors
from app.config import get_settings
from app.db import get_engine
from app.routes import dev, files, internal, jobs, projects, voices
from app.services import queue, uploads

log = logging.getLogger("ohun")


class DropQueryStrings(logging.Filter):
    """Section 9: logs never contain signed links or tokens. Access lines keep the path, never the query."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple) and len(record.args) >= 3 and isinstance(record.args[2], str):
            args = list(record.args)
            args[2] = args[2].split("?", 1)[0]
            record.args = tuple(args)
        return True


logging.getLogger("uvicorn.access").addFilter(DropQueryStrings())
SWEEP_EVERY_S = 60


async def sweeper() -> None:
    while True:
        await asyncio.sleep(SWEEP_EVERY_S)
        try:
            async with get_engine().begin() as conn:
                lost = await queue.sweep(conn)
                await uploads.sweep_expired(conn)
            if lost:
                log.warning("marked %d jobs WORKER_LOST", lost)
        except Exception:
            log.exception("sweep failed")


@contextlib.asynccontextmanager
async def lifespan(_: FastAPI):
    task = asyncio.create_task(sweeper())
    yield
    task.cancel()


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(title=f"{s.product_name} API", version="0.1.0", lifespan=lifespan)
    errors.install(app)
    app.add_middleware(CORSMiddleware, allow_origins=[s.app_url], allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
                       allow_headers=["authorization", "content-type", "idempotency-key"])

    @app.middleware("http")
    async def request_id(request: Request, call_next):
        request.state.request_id = uuid.uuid4().hex
        response = await call_next(request)
        response.headers["x-request-id"] = request.state.request_id
        return response

    @app.get("/health")
    async def health():
        return {"ok": True, "fake_engines": s.fake_engines}

    app.include_router(jobs.router)
    app.include_router(voices.router)
    app.include_router(projects.router)
    app.include_router(files.router)
    app.include_router(internal.router)
    if s.fake_engines:
        app.include_router(dev.router)
    return app


app = create_app()
