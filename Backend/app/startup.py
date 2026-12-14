from __future__ import annotations

import logging
from pathlib import Path

from app import auth, config

logger = logging.getLogger("ai_sentinel.startup")


class ConfigError(RuntimeError):
    pass


def _inside(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def validate_runtime_config() -> None:
    errors = list(auth.auth_manager.settings.validation_errors())
    ranges = {
        "AI_SENTINEL_MAX_VIDEO_MB": (config.MAX_VIDEO_MB, 1, 10240),
        "AI_SENTINEL_VIDEO_QUEUE_MAX": (config.VIDEO_QUEUE_MAX, 1, 10000),
        "AI_SENTINEL_MAX_HAZARD_ZONES": (config.HAZARD_ZONE_MAX_ZONES, 1, 1000),
        "AI_SENTINEL_REPORT_MAX_INCIDENTS": (config.REPORT_MAX_INCIDENTS, 1, 100000),
        "AI_SENTINEL_REPORT_PDF_MAX_ROWS": (config.REPORT_PDF_MAX_ROWS, 1, 10000),
        "AI_SENTINEL_RATE_LIMIT_WINDOW_SECONDS": (config.RATE_LIMIT_WINDOW_SECONDS, 1, 3600),
        "AI_SENTINEL_RATE_LIMIT_DEFAULT": (config.RATE_LIMIT_DEFAULT, 0, 100000),
        "AI_SENTINEL_BACKUP_MAX_FILES": (config.BACKUP_MAX_FILES, 1, 1000000),
        "AI_SENTINEL_VIDEO_SHUTDOWN_TIMEOUT_SECONDS": (config.VIDEO_SHUTDOWN_TIMEOUT_SECONDS, 0.1, 120),
    }
    for name, (value, minimum, maximum) in ranges.items():
        if not minimum <= value <= maximum:
            errors.append(f"{name} must be between {minimum} and {maximum}.")
    if config.LOG_LEVEL not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
        errors.append("AI_SENTINEL_LOG_LEVEL must be DEBUG, INFO, WARNING, ERROR, or CRITICAL.")

    writable_paths = {
        "AI_SENTINEL_RUNTIME_DIR": config.RUNTIME_DIR,
        "AI_SENTINEL_JOBS_DIR": config.JOBS_DIR,
        "AI_SENTINEL_ZONES_DIR": config.HAZARD_ZONES_DIR,
        "AI_SENTINEL_REPORTS_DIR": config.REPORTS_DIR,
        "AI_SENTINEL_INCIDENTS_DB": config.INCIDENTS_DB,
        "AI_SENTINEL_BACKUPS_DIR": config.BACKUPS_DIR,
    }
    for name, value in writable_paths.items():
        if _inside(value, config.PROJECT_ROOT):
            errors.append(f"{name} must resolve outside the project tree.")
        if _inside(value, config.RESULTS_DIR):
            errors.append(f"{name} must not be inside AI_SENTINEL_RESULTS_DIR.")
    if _inside(config.JOBS_DIR, config.RESULTS_DIR) or _inside(config.HAZARD_ZONES_DIR, config.RESULTS_DIR):
        errors.append("Operational runtime data must not be stored with canonical results.")

    if errors:
        raise ConfigError(" ".join(errors))


def initialize_runtime() -> None:
    validate_runtime_config()
    for directory in (
        config.RUNTIME_DIR,
        config.JOBS_DIR,
        config.HAZARD_ZONES_DIR,
        config.REPORTS_DIR,
        config.INCIDENTS_DB.parent,
        config.BACKUPS_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)
    if auth.auth_manager.enabled:
        logger.info("authentication_enabled", extra={"event": "authentication_enabled"})
    else:
        logger.warning(
            "authentication_disabled development_only=true",
            extra={"event": "authentication_disabled"},
        )
