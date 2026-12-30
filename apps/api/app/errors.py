"""The error shape from section 7: {"error": {"code", "message", "field", "request_id"}}."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

# Codes listed in section 7, plus generic codes for requests the API itself rejects.
MESSAGES = {
    "SAMPLE_TOO_SHORT": "This clip is too short. Record at least 8 seconds.",
    "SAMPLE_TOO_LONG": "This clip is too long. Keep it under 25 seconds.",
    "SAMPLE_TOO_NOISY": "There is too much background noise. Try a quieter room.",
    "SAMPLE_WORDS_MISMATCH": "The recording didn't match the passage. Read it exactly as written and try again.",
    "SAMPLE_CLIPPED": "The recording is too loud and distorted. Move a little further from the mic.",
    "CONSENT_EXPIRED": "Time ran out for that phrase. Ask for a new one.",
    "CONSENT_WORDS_MISMATCH": "The words didn't match the phrase. Try again.",
    "CONSENT_VOICE_MISMATCH": "That voice doesn't match your samples.",
    "VOICE_NOT_READY": "This voice isn't ready yet.",
    "LINE_TOO_LONG": "This line is too long. Split it into shorter lines.",
    "LANGUAGE_NOT_SUPPORTED": "This language isn't supported yet.",
    "INSUFFICIENT_CREDIT": "You don't have enough credit for this.",
    "CONTENT_BLOCKED": "This script can't be made.",
    "ENGINE_FAILED": "Something went wrong making the audio. Your credit was returned. Try again.",
    "WORKER_LOST": "Something went wrong making the audio. Your credit was returned. Try again.",
    "RATE_LIMITED": "Too many requests. Wait a moment and try again.",
    "NOT_FOUND": "Not found.",
    "CANCELLED": "The check was stopped. Try again.",
    "UPLOAD_INVALID": "That file isn't a recording we can use. Record it again.",
    "UNAUTHENTICATED": "Please sign in.",
    "IDEMPOTENCY_KEY_REQUIRED": "This request needs an Idempotency-Key header.",
    "INVALID_REQUEST": "Some of the details sent were not valid.",
    "CONFLICT": "That can't be done in the current state.",
}


class ApiError(Exception):
    def __init__(self, code: str, status: int, field: str | None = None, message: str | None = None):
        self.code, self.status, self.field = code, status, field
        self.message = message or MESSAGES[code]


def body(request: Request, code: str, message: str, field: str | None = None) -> dict:
    return {"error": {"code": code, "message": message, "field": field,
                      "request_id": getattr(request.state, "request_id", None)}}


def install(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def api_error(request: Request, exc: ApiError):
        return JSONResponse(body(request, exc.code, exc.message, exc.field), status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError):
        first = exc.errors()[0] if exc.errors() else {}
        field = ".".join(str(p) for p in first.get("loc", [])[1:]) or None
        return JSONResponse(body(request, "INVALID_REQUEST", MESSAGES["INVALID_REQUEST"], field), status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        code = "NOT_FOUND" if exc.status_code == 404 else "INVALID_REQUEST"
        return JSONResponse(body(request, code, MESSAGES[code]), status_code=exc.status_code)
