"""Error envelope {code, message, request_id} (owner: Abi). No internal details leak."""
import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.ids import new_id

log = logging.getLogger("thunai")

MESSAGES = {
    "VALIDATION_ERROR": "Request body is invalid.",
    "UNAUTHENTICATED": "Authentication required.",
    "FORBIDDEN": "You do not have permission for this action.",
    "CONSENT_REQUIRED": "The patient has not shared this information.",
    "NOT_FOUND": "Resource not found.",
    "INVALID_STATE": "This action is not allowed in the current state.",
    "PAYLOAD_TOO_LARGE": "Audio exceeds the allowed size or length.",
    "UNSUPPORTED_MEDIA_TYPE": "Audio format is not supported.",
    "RATE_LIMITED": "Please wait a moment and try again.",
    "PROVIDER_UNAVAILABLE": "The service is temporarily unavailable.",
    "STORAGE_UNAVAILABLE": "Stored data could not be changed. Nothing was reported as done; please try again.",
    "INTERNAL_ERROR": "Something went wrong.",
}
STATUS = {"VALIDATION_ERROR": 400, "UNAUTHENTICATED": 401, "FORBIDDEN": 403, "CONSENT_REQUIRED": 403,
          "NOT_FOUND": 404, "INVALID_STATE": 409, "PAYLOAD_TOO_LARGE": 413,
          "UNSUPPORTED_MEDIA_TYPE": 415, "RATE_LIMITED": 429, "PROVIDER_UNAVAILABLE": 503, "STORAGE_UNAVAILABLE": 503,
          "INTERNAL_ERROR": 500}


class ApiError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _envelope(request: Request, code: str, headers=None) -> JSONResponse:
    rid = getattr(request.state, "request_id", None) or new_id("req")
    return JSONResponse(status_code=STATUS[code], headers=headers,
                        content={"code": code, "message": MESSAGES[code], "request_id": rid})


def install(app: FastAPI) -> None:
    @app.middleware("http")
    async def request_id(request: Request, call_next):
        request.state.request_id = new_id("req")
        response = await call_next(request)
        response.headers["X-Request-Id"] = request.state.request_id
        return response

    @app.exception_handler(ApiError)
    async def api_error(request: Request, exc: ApiError):
        headers = {"WWW-Authenticate": "Bearer"} if exc.code == "UNAUTHENTICATED" else None
        return _envelope(request, exc.code, headers)

    @app.exception_handler(RequestValidationError)
    async def validation(request: Request, exc: RequestValidationError):
        return _envelope(request, "VALIDATION_ERROR")

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        code = {401: "UNAUTHENTICATED", 403: "FORBIDDEN", 404: "NOT_FOUND"}.get(exc.status_code, "VALIDATION_ERROR")
        return _envelope(request, code)

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        log.error("unhandled error request_id=%s type=%s", getattr(request.state, "request_id", "-"),
                  type(exc).__name__)
        return _envelope(request, "INTERNAL_ERROR")
