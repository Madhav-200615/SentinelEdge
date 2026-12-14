"""Consistent, additive API error envelopes (Phase B7).

Existing ``detail`` values are preserved exactly. The machine-readable
``error`` object is additive, so older clients continue to work unchanged.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.logging_config import current_request_id, sanitize_log_text

logger = logging.getLogger("ai_sentinel.errors")


class CodedHTTPException(StarletteHTTPException):
    """HTTP exception with an explicit machine-readable error code."""

    def __init__(self, status_code: int, detail: str, *, code: str, headers=None):
        super().__init__(status_code=status_code, detail=detail, headers=headers)
        self.code = code


_CODES = {
    400: "BAD_REQUEST",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    413: "PAYLOAD_TOO_LARGE",
    415: "UNSUPPORTED_MEDIA_TYPE",
    416: "RANGE_NOT_SATISFIABLE",
    422: "VALIDATION_ERROR",
    429: "TOO_MANY_REQUESTS",
    500: "INTERNAL_ERROR",
    503: "SERVICE_UNAVAILABLE",
}


def _request_id() -> str | None:
    return current_request_id()


def _message(detail) -> str:
    if isinstance(detail, str):
        return detail
    if isinstance(detail, dict):
        value = detail.get("message") or detail.get("detail")
        if isinstance(value, str):
            return value
    return "The request could not be completed."


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException):
        code = getattr(exc, "code", None) or _CODES.get(exc.status_code, "HTTP_ERROR")
        payload = {
            "detail": exc.detail,
            "error": {"code": code, "message": _message(exc.detail)},
        }
        if _request_id():
            payload["request_id"] = _request_id()
        return JSONResponse(
            status_code=exc.status_code,
            content=payload,
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        payload = {
            "detail": exc.errors(),
            "error": {"code": "VALIDATION_ERROR", "message": "Request validation failed."},
        }
        if _request_id():
            payload["request_id"] = _request_id()
        return JSONResponse(status_code=422, content=payload)

    @app.exception_handler(FileNotFoundError)
    async def data_unavailable_handler(request: Request, exc: FileNotFoundError):
        message = "A required canonical data file is unavailable."
        payload = {
            "detail": message,
            "error": {"code": "DATA_UNAVAILABLE", "message": message},
        }
        if _request_id():
            payload["request_id"] = _request_id()
        return JSONResponse(status_code=503, content=payload)

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        logger.error(
            "unhandled_exception type=%s detail=%s",
            type(exc).__name__,
            sanitize_log_text(exc),
            extra={"event": "unhandled_exception"},
        )
        message = "The request could not be completed."
        payload = {
            "detail": message,
            "error": {"code": "INTERNAL_ERROR", "message": message},
        }
        if _request_id():
            payload["request_id"] = _request_id()
        return JSONResponse(status_code=500, content=payload)
