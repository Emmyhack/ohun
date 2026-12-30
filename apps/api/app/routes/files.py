"""Local storage behind signed links (development driver). Links expire within 10 minutes."""

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, Response

from app.errors import ApiError
from app.services import storage

router = APIRouter(prefix="/v1/files")
MAX_UPLOAD_BYTES = 50 * 1024 * 1024


@router.get("/{key:path}")
async def download(key: str, expires: int, sig: str):
    if not storage.check("GET", key, expires, sig) or not storage.exists(key):
        raise ApiError("NOT_FOUND", 404)
    return FileResponse(storage.path_for(key), media_type="audio/wav")


@router.put("/{key:path}", status_code=204)
async def upload(key: str, expires: int, sig: str, request: Request):
    if not storage.check("PUT", key, expires, sig):
        raise ApiError("NOT_FOUND", 404)
    data = await request.body()
    if len(data) > MAX_UPLOAD_BYTES:
        raise ApiError("INVALID_REQUEST", 413, message="File too large.")
    path = storage.path_for(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return Response(status_code=204)
