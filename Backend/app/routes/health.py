import os

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app import auth, config
from app.config import APP_VERSION, RISK_EVENTS_FILE, RISK_SUMMARY_FILE
from app.schemas import HealthResponse

router = APIRouter(tags=["Health"])

@router.get("/health", response_model=HealthResponse)
def health():
    return {"status":"ok", "service":"AI Sentinel Backend",
            "risk_events_file_exists":RISK_EVENTS_FILE.exists(),
            "risk_summary_file_exists":RISK_SUMMARY_FILE.exists()}


@router.get("/ready")
def readiness():
    manager = auth.auth_manager
    checks = {
        "runtime_writable": config.RUNTIME_DIR.exists() and os.access(config.RUNTIME_DIR, os.W_OK),
        "jobs_writable": config.JOBS_DIR.exists() and os.access(config.JOBS_DIR, os.W_OK),
        "zones_writable": config.HAZARD_ZONES_DIR.exists() and os.access(config.HAZARD_ZONES_DIR, os.W_OK),
        "reports_writable": config.REPORTS_DIR.exists() and os.access(config.REPORTS_DIR, os.W_OK),
        "incidents_writable": config.INCIDENTS_DB.parent.exists()
        and os.access(config.INCIDENTS_DB.parent, os.W_OK),
        "backups_writable": config.BACKUPS_DIR.parent.exists()
        and os.access(config.BACKUPS_DIR.parent, os.W_OK),
        "auth_configured": not manager.enabled or not manager.settings.validation_errors(),
    }
    ready = all(checks.values())
    return JSONResponse(
        status_code=200 if ready else 503,
        content={
            "status": "ready" if ready else "not_ready",
            "service": "AI Sentinel Backend",
            "version": APP_VERSION,
            "auth_required": manager.enabled,
            "checks": checks,
        },
    )
