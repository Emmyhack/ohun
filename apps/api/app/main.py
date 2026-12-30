import asyncio
import contextlib
import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app import errors
from app.config import get_settings
from app.db import get_engine
from app.routes import dev, files, internal, jobs
from app.services import queue

log = logging.getLogger("ohun")
SWEEP_EVERY_S = 60


async def sweeper() -> None:
    while True:
        await asyncio.sleep(SWEEP_EVERY_S)
        try:
            async with get_engine().begin() as conn:
                lost = await queue.sweep(conn)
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
    app.add_middleware(CORSMiddleware, allow_origins=[s.app_url], allow_methods=["*"],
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
    app.include_router(files.router)
    app.include_router(internal.router)
    if s.fake_engines:
        app.include_router(dev.router)
    return app


app = create_app()
