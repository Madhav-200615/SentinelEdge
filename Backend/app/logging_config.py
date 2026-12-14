from __future__ import annotations

import json
import logging
import re
import sys
import uuid
from contextvars import ContextVar
from datetime import datetime, timezone
from typing import Any

from app import config

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_REDACTIONS = (
    (
        re.compile(r"(?i)\b(authorization|proxy-authorization)\b\s*[:=]\s*(?:bearer\s+)?[^\s,;]+"),
        r"\1=[REDACTED]",
    ),
    (
        re.compile(
            r"(?i)\b(password|passwd|password_hash|secret|token|api[_-]?key|"
            r"authorization|cookie|set-cookie|session)\b\s*[:=]\s*[\"']?[^\"'\s,;]+"
        ),
        r"\1=[REDACTED]",
    ),
    (re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]+"), "Bearer [REDACTED]"),
    (
        re.compile(r"(?<![\w])/(?:Users|home|private|tmp|var|Volumes|opt|srv|etc|mnt|root)(?:/[^\s,;)\]}]+)+"),
        "[PATH]",
    ),
    (re.compile(r"(?<![\w])[A-Za-z]:\\[^\s,;)\]}]+"), "[PATH]"),
    (re.compile(r"(?i)file://[^\s,;)\]}]+"), "file://[REDACTED]"),
)
_EXTRA_FIELDS = (
    "event",
    "method",
    "path",
    "status",
    "duration_ms",
    "client",
    "rule",
    "component",
    "backup_id",
    "limit",
    "retry_after",
)


def sanitize_log_text(value: Any) -> str:
    text = str(value).replace("\r", " ").replace("\n", " ")
    for pattern, replacement in _REDACTIONS:
        text = pattern.sub(replacement, text)
    return text


def current_request_id() -> str | None:
    return request_id_var.get()


def valid_request_id(value: str | None) -> str | None:
    if value and _REQUEST_ID_RE.fullmatch(value):
        return value
    return None


def new_request_id() -> str:
    return uuid.uuid4().hex


class RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if not getattr(record, "request_id", None):
            record.request_id = current_request_id() or "-"
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": sanitize_log_text(record.getMessage()),
            "request_id": getattr(record, "request_id", None) or current_request_id() or "-",
        }
        for field in _EXTRA_FIELDS:
            value = getattr(record, field, None)
            if value is not None:
                payload[field] = sanitize_log_text(value) if isinstance(value, str) else value
        if record.exc_info and config.LOG_INCLUDE_TRACEBACKS:
            payload["exception"] = sanitize_log_text(self.formatException(record.exc_info))
        return json.dumps(payload, separators=(",", ":"), ensure_ascii=True)


def configure_logging() -> None:
    level = getattr(logging, config.LOG_LEVEL, logging.INFO)
    handler = logging.StreamHandler(sys.stdout)
    handler.addFilter(RequestIdFilter())
    if config.LOG_JSON:
        handler.setFormatter(JsonFormatter())
    else:
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s [%(request_id)s] %(name)s: %(message)s")
        )
    logging.basicConfig(level=level, handlers=[handler], force=True)
    for name in ("uvicorn", "uvicorn.error"):
        logger = logging.getLogger(name)
        logger.handlers = []
        logger.propagate = True
    logging.getLogger("uvicorn.access").disabled = True
