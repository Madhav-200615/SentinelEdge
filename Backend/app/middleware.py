from __future__ import annotations

import ipaddress
import json
import logging
import time
from http.cookies import SimpleCookie

from starlette.datastructures import Headers

from app import auth, config
from app.logging_config import (
    current_request_id,
    new_request_id,
    request_id_var,
    sanitize_log_text,
    valid_request_id,
)
from app.services import rate_limit

logger = logging.getLogger("ai_sentinel.request")

PUBLIC_PATHS = frozenset({"/api/health", "/api/ready", "/api/auth/login"})


async def _send_json(scope, receive, send, status: int, payload: dict, headers: dict[str, str] | None = None):
    body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    response_headers = [
        (b"content-type", b"application/json"),
        (b"content-length", str(len(body)).encode("ascii")),
    ]
    for key, value in (headers or {}).items():
        response_headers.append((key.lower().encode("latin-1"), str(value).encode("latin-1")))
    await send({"type": "http.response.start", "status": status, "headers": response_headers})
    await send({"type": "http.response.body", "body": body, "more_body": False})


def _error_payload(code: str, message: str) -> dict:
    request_id = current_request_id()
    payload = {
        "detail": message,
        "error": {"code": code, "message": message},
    }
    if request_id:
        payload["request_id"] = request_id
    return payload


class RequestContextMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        request_id = valid_request_id(headers.get("x-request-id")) or new_request_id()
        token = request_id_var.set(request_id)
        start = time.perf_counter()
        status_code = 500
        response_started = False

        async def send_wrapper(message):
            nonlocal status_code, response_started
            if message["type"] == "http.response.start":
                status_code = message["status"]
                response_started = True
                response_headers = [
                    (key, value)
                    for key, value in message.get("headers", [])
                    if key.lower() != b"x-request-id"
                ]
                response_headers.append((b"x-request-id", request_id.encode("ascii")))
                message["headers"] = response_headers
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception as exc:
            logger.error(
                "unhandled_exception type=%s detail=%s",
                type(exc).__name__,
                sanitize_log_text(exc),
                extra={"event": "unhandled_exception"},
                exc_info=config.LOG_INCLUDE_TRACEBACKS,
            )
            if response_started:
                raise
            status_code = 500
            await _send_json(
                scope,
                receive,
                send_wrapper,
                500,
                _error_payload("INTERNAL_ERROR", "The request could not be completed."),
            )
        finally:
            duration_ms = round((time.perf_counter() - start) * 1000, 2)
            logger.info(
                "%s %s -> %s",
                scope.get("method", "-"),
                scope.get("path", "-"),
                status_code,
                extra={
                    "event": "request_completed",
                    "method": scope.get("method", "-"),
                    "path": scope.get("path", "-"),
                    "status": status_code,
                    "duration_ms": duration_ms,
                },
            )
            request_id_var.reset(token)


def _client_key(scope) -> str:
    headers = Headers(scope=scope)
    if config.TRUST_PROXY_HEADERS:
        forwarded = headers.get("x-forwarded-for", "").split(",", 1)[0].strip()
        try:
            return str(ipaddress.ip_address(forwarded))
        except ValueError:
            pass
    client = scope.get("client")
    if client and client[0]:
        try:
            return str(ipaddress.ip_address(client[0]))
        except ValueError:
            return str(client[0])[:64]
    return "unknown"


class RateLimitMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("method") == "OPTIONS":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "/").rstrip("/") or "/"
        decision = rate_limit.rate_limiter.check(
            scope.get("method", "GET"),
            path,
            _client_key(scope),
        )
        if not decision.allowed:
            logger.warning(
                "rate_limit_exceeded path=%s rule=%s",
                scope.get("path", "-"),
                decision.rule,
                extra={
                    "event": "rate_limit_exceeded",
                    "path": scope.get("path", "-"),
                    "rule": decision.rule,
                    "limit": decision.limit,
                    "retry_after": decision.retry_after,
                },
            )
            await _send_json(
                scope,
                receive,
                send,
                429,
                _error_payload("TOO_MANY_REQUESTS", "Too many requests. Retry after the indicated delay."),
                headers={
                    "Retry-After": str(decision.retry_after),
                    "X-RateLimit-Limit": str(decision.limit),
                    "X-RateLimit-Remaining": "0",
                },
            )
            return
        await self.app(scope, receive, send)


def _bearer_token(headers: Headers) -> str | None:
    authorization = headers.get("authorization")
    if authorization is None:
        return None
    scheme, _, value = authorization.partition(" ")
    if scheme.lower() != "bearer" or not value.strip():
        raise auth.AuthError(401, "INVALID_TOKEN", "Authorization must use a Bearer token.")
    return value.strip()


def _cookie_token(headers: Headers) -> str | None:
    raw_cookie = headers.get("cookie")
    if not raw_cookie:
        return None
    cookie = SimpleCookie()
    try:
        cookie.load(raw_cookie)
    except Exception:
        return None
    morsel = cookie.get(config.AUTH_COOKIE_NAME)
    return morsel.value if morsel else None


class AuthMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("method") == "OPTIONS":
            await self.app(scope, receive, send)
            return

        manager = auth.auth_manager
        path = scope.get("path", "/").rstrip("/") or "/"
        if not manager.enabled:
            scope.setdefault("state", {})["auth"] = {
                "sub": "development-supervisor",
                "role": "supervisor",
                "auth_disabled": True,
            }
            await self.app(scope, receive, send)
            return
        if path in PUBLIC_PATHS:
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        try:
            token = _bearer_token(headers) or _cookie_token(headers)
            if not token:
                raise auth.AuthError(401, "NOT_AUTHENTICATED", "Authentication is required.")
            claims = manager.verify_token(token)
        except auth.AuthConfigError:
            logger.error(
                "authentication_configuration_unavailable",
                extra={"event": "authentication_configuration_unavailable"},
            )
            await _send_json(
                scope,
                receive,
                send,
                503,
                _error_payload("AUTH_UNAVAILABLE", "Authentication is temporarily unavailable."),
            )
            return
        except auth.AuthError as exc:
            headers_out = {"WWW-Authenticate": "Bearer"} if exc.status_code == 401 else None
            await _send_json(
                scope,
                receive,
                send,
                exc.status_code,
                _error_payload(exc.code, exc.detail),
                headers=headers_out,
            )
            return

        scope.setdefault("state", {})["auth"] = claims
        await self.app(scope, receive, send)
