from __future__ import annotations

import math
import threading
import time
from dataclasses import dataclass

from app import config


@dataclass(frozen=True)
class RateLimitRule:
    method: str
    path: str
    limit: int
    window_seconds: int
    prefix: bool = False
    name: str = ""


@dataclass(frozen=True)
class RateLimitDecision:
    allowed: bool
    limit: int
    remaining: int
    retry_after: int
    rule: str


DEFAULT_RULES = (
    RateLimitRule("POST", "/api/auth/login", 5, 60, name="auth_login"),
    RateLimitRule("POST", "/api/analyze", 6, 60, name="analysis"),
    RateLimitRule("POST", "/api/video/jobs", 6, 60, name="video_create"),
    RateLimitRule("POST", "/api/video/uploads", 4, 60, name="video_upload"),
    RateLimitRule("POST", "/api/reports", 10, 60, name="report_create"),
    RateLimitRule("POST", "/api/incidents/sync", 6, 60, name="incident_sync"),
    RateLimitRule("POST", "/api/admin/backups", 2, 60, name="backup_create"),
)


class RateLimiter:
    def __init__(
        self,
        *,
        enabled: bool = True,
        rules: tuple[RateLimitRule, ...] = DEFAULT_RULES,
        window_seconds: int = 60,
        default_limit: int = 300,
    ):
        self.enabled = enabled
        self.rules = rules
        self.window_seconds = max(1, int(window_seconds))
        self.default_limit = max(0, int(default_limit))
        self._events: dict[tuple[str, str], list[float]] = {}
        self._lock = threading.Lock()

    def _match(self, method: str, path: str) -> RateLimitRule | None:
        method = method.upper()
        candidates = [
            rule
            for rule in self.rules
            if rule.method == method
            and (path.startswith(rule.path) if rule.prefix else path == rule.path)
        ]
        if candidates:
            return max(candidates, key=lambda rule: len(rule.path))
        if self.default_limit:
            return RateLimitRule(method, "", self.default_limit, self.window_seconds, name="default")
        return None

    def check(self, method: str, path: str, client: str, *, now: float | None = None) -> RateLimitDecision:
        rule = self._match(method, path)
        if not self.enabled or rule is None:
            return RateLimitDecision(True, 0, 0, 0, "disabled")
        now = time.monotonic() if now is None else now
        window = max(1, int(rule.window_seconds or self.window_seconds))
        key = (client, rule.name or f"{rule.method}:{rule.path}")
        cutoff = now - window
        with self._lock:
            bucket = self._events.setdefault(key, [])
            while bucket and bucket[0] <= cutoff:
                bucket.pop(0)
            if len(bucket) >= rule.limit:
                retry_after = max(1, math.ceil(window - (now - bucket[0])))
                return RateLimitDecision(False, rule.limit, 0, retry_after, rule.name)
            bucket.append(now)
            remaining = max(0, rule.limit - len(bucket))
            if len(self._events) > 20000:
                self._purge(cutoff)
        return RateLimitDecision(True, rule.limit, remaining, 0, rule.name)

    def _purge(self, cutoff: float) -> None:
        stale = [key for key, values in self._events.items() if not values or values[-1] <= cutoff]
        for key in stale:
            self._events.pop(key, None)

    def reset(self) -> None:
        with self._lock:
            self._events.clear()


rate_limiter = RateLimiter(
    enabled=not config.RATE_LIMIT_DISABLED,
    window_seconds=config.RATE_LIMIT_WINDOW_SECONDS,
    default_limit=config.RATE_LIMIT_DEFAULT,
)
