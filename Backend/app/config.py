from pathlib import Path
import os

try:
    from dotenv import load_dotenv
    # Load backend .env first so runtime config and secrets are available when
    # backend is started from repo root/other cwd. Do not override existing env.
    _backend_env = Path(__file__).resolve().parent.parent / ".env"
    if _backend_env.exists():
        load_dotenv(_backend_env, override=False)
    load_dotenv(override=False)
except Exception:
    pass

APP_VERSION = "1.5.0"

PROJECT_ROOT = Path(os.getenv("AI_SENTINEL_PROJECT_ROOT", str(Path(__file__).resolve().parents[5])))
DEFAULT_RESULTS_DIR = PROJECT_ROOT / "6_RESULTS" / "08_RISK_ENGINE" / "RE-003"
RESULTS_DIR = Path(os.getenv("AI_SENTINEL_RESULTS_DIR", str(DEFAULT_RESULTS_DIR)))
RISK_EVENTS_FILE = RESULTS_DIR / "risk_events.json"
RISK_SUMMARY_FILE = RESULTS_DIR / "risk_summary.json"
FUSED_EVENTS_FILE = Path(os.getenv("AI_SENTINEL_FUSED_EVENTS_FILE", str(PROJECT_ROOT / "6_RESULTS/07_EVENT_FUSION/EF-004/fused_events.json")))
TRACKING_FILE = PROJECT_ROOT / "6_RESULTS/04_WORKER_TRACKING/WD-002/worker_tracking.json"
POSE_FILE = PROJECT_ROOT / "6_RESULTS/05_POSE_ESTIMATION/POSE-001/pose_observations.json"
HAZARD_FILE = PROJECT_ROOT / "6_RESULTS/06_HAZARD_ZONE/HZ-001/hazard_zone_events.json"

# --- Recorded-video workflow (Phase B3) ---

# Runtime storage lives OUTSIDE the project tree by default so canonical
# artifacts and trained models are never written to by the video workflow.
RUNTIME_DIR = Path(os.getenv("AI_SENTINEL_RUNTIME_DIR", str(Path.home() / ".cache" / "AI-SENTINEL")))
JOBS_DIR = Path(os.getenv("AI_SENTINEL_JOBS_DIR", str(RUNTIME_DIR / "video_jobs")))

# Hazard-zone configurations also live outside the project tree. They are
# normalized, per project video or per job, and never modify canonical HZ-001.
HAZARD_ZONES_DIR = Path(os.getenv("AI_SENTINEL_ZONES_DIR", str(RUNTIME_DIR / "hazard_zones")))
HAZARD_ZONE_MAX_ZONES = int(os.getenv("AI_SENTINEL_MAX_HAZARD_ZONES", "50"))

MAX_VIDEO_MB = int(os.getenv("AI_SENTINEL_MAX_VIDEO_MB", "512"))
VIDEO_FRAME_STRIDE_DEFAULT = int(os.getenv("AI_SENTINEL_VIDEO_FRAME_STRIDE", "1"))
VIDEO_MAX_FRAMES_DEFAULT = int(os.getenv("AI_SENTINEL_VIDEO_MAX_FRAMES", "0"))  # 0 = process all sampled frames
VIDEO_CONF_DEFAULT = float(os.getenv("AI_SENTINEL_VIDEO_CONF", "0.25"))
ALLOWED_VIDEO_EXTS = {".mp4", ".avi", ".mov", ".mkv", ".webm"}
VIDEO_MEDIA_TYPES = {
    ".mp4": "video/mp4",
    ".avi": "video/x-msvideo",
    ".mov": "video/quicktime",
    ".mkv": "video/x-matroska",
    ".webm": "video/webm",
}

# --- Authentication and operational security (Phase B9) ---

AUTH_DISABLED = os.getenv("AI_SENTINEL_AUTH_DISABLED", "0").strip().lower() in {"1", "true", "yes", "on"}
AUTH_USERNAME = os.getenv("AI_SENTINEL_AUTH_USERNAME", "supervisor").strip()
AUTH_PASSWORD_HASH = os.getenv("AI_SENTINEL_AUTH_PASSWORD_HASH", "").strip()
AUTH_SECRET = os.getenv("AI_SENTINEL_AUTH_SECRET", "")
AUTH_TOKEN_TTL_SECONDS = int(os.getenv("AI_SENTINEL_AUTH_TOKEN_TTL_SECONDS", "28800"))
AUTH_COOKIE_NAME = "ai_sentinel_session"
AUTH_COOKIE_SECURE = os.getenv("AI_SENTINEL_AUTH_COOKIE_SECURE", "0").strip().lower() in {"1", "true", "yes", "on"}
AUTH_COOKIE_SAMESITE = os.getenv("AI_SENTINEL_AUTH_COOKIE_SAMESITE", "lax").strip().lower()
AUTH_COOKIE_PATH = "/"

RATE_LIMIT_DISABLED = os.getenv("AI_SENTINEL_RATE_LIMIT_DISABLED", "0").strip().lower() in {"1", "true", "yes", "on"}
RATE_LIMIT_WINDOW_SECONDS = int(os.getenv("AI_SENTINEL_RATE_LIMIT_WINDOW_SECONDS", "60"))
RATE_LIMIT_DEFAULT = int(os.getenv("AI_SENTINEL_RATE_LIMIT_DEFAULT", "300"))
TRUST_PROXY_HEADERS = os.getenv("AI_SENTINEL_TRUST_PROXY_HEADERS", "0").strip().lower() in {"1", "true", "yes", "on"}

LOG_LEVEL = os.getenv("AI_SENTINEL_LOG_LEVEL", "INFO").strip().upper()
LOG_JSON = os.getenv("AI_SENTINEL_LOG_JSON", "1").strip().lower() in {"1", "true", "yes", "on"}
LOG_INCLUDE_TRACEBACKS = os.getenv("AI_SENTINEL_LOG_INCLUDE_TRACEBACKS", "0").strip().lower() in {"1", "true", "yes", "on"}

BACKUPS_DIR = Path(os.getenv("AI_SENTINEL_BACKUPS_DIR", str(RUNTIME_DIR / "backups")))
BACKUP_MAX_FILES = int(os.getenv("AI_SENTINEL_BACKUP_MAX_FILES", "10000"))

# --- Recorded-video queue limits (Phase B9) ---
VIDEO_QUEUE_MAX = int(os.getenv("AI_SENTINEL_VIDEO_QUEUE_MAX", "50"))
VIDEO_SHUTDOWN_TIMEOUT_SECONDS = float(os.getenv("AI_SENTINEL_VIDEO_SHUTDOWN_TIMEOUT_SECONDS", "10"))

# --- Browser access (Phase B7) ---

# Credentialed CORS never uses a wildcard. Local development origins are
# explicit; production deployments must provide their own allowlist.
DEFAULT_CORS_ORIGINS = (
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:4173",
    "http://127.0.0.1:4173",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
)


def parse_cors_origins(raw: str | None = None) -> tuple[str, ...]:
    """Parse an explicit comma-separated CORS allowlist.

    A wildcard is rejected because the application permits credentials. This
    fails fast rather than silently weakening browser isolation.
    """
    if raw is None:
        raw = os.getenv("AI_SENTINEL_CORS_ORIGINS", "")
    origins = tuple(item.strip().rstrip("/") for item in raw.split(",") if item.strip())
    if not origins:
        return DEFAULT_CORS_ORIGINS
    if "*" in origins:
        raise RuntimeError(
            "AI_SENTINEL_CORS_ORIGINS must list explicit origins; '*' is not allowed with credentials."
        )
    return origins


CORS_ORIGINS = parse_cors_origins()

# --- Report center (Phase B4) ---

# Reports (metadata + artifacts) also live outside the project tree by default,
# so canonical result artifacts are never written to by report generation.
REPORTS_DIR = Path(os.getenv("AI_SENTINEL_REPORTS_DIR", str(RUNTIME_DIR / "reports")))
REPORT_FORMATS = ("json", "csv", "pdf")
REPORT_MEDIA_TYPES = {
    "json": "application/json",
    "csv": "text/csv",
    "pdf": "application/pdf",
}
# Incident fetch ceiling mirrors the existing RAG report convention (limit=5000).
REPORT_MAX_INCIDENTS = int(os.getenv("AI_SENTINEL_REPORT_MAX_INCIDENTS", "5000"))
# PDF tables are truncated to keep generation fast and files small.
REPORT_PDF_MAX_ROWS = int(os.getenv("AI_SENTINEL_REPORT_PDF_MAX_ROWS", "500"))

# --- Incident management & audit trail (Phase B5) ---

# Persistent incident DB lives OUTSIDE the project tree by default, using the
# Python standard library sqlite3 module (no new dependency). Never inside the
# project tree and never under 6_RESULTS.
INCIDENTS_DB = Path(os.getenv("AI_SENTINEL_INCIDENTS_DB", str(RUNTIME_DIR / "incidents" / "incidents.sqlite3")))

# Canonical source run identifier recorded on every ingested incident.
INCIDENT_SOURCE_RUN = os.getenv("AI_SENTINEL_INCIDENT_SOURCE_RUN", "RE-003")
# Optional minimum risk level for ingestion (LOW/MEDIUM/HIGH/CRITICAL). Empty = no floor.
INCIDENT_MIN_LEVEL = (os.getenv("AI_SENTINEL_INCIDENT_MIN_LEVEL", "").strip().upper() or None)
# Optional cap on incidents created per sync call (0 = no cap).
INCIDENT_MAX_SYNC = int(os.getenv("AI_SENTINEL_INCIDENT_MAX_SYNC", "0"))

# Documented, read-only allowlist of project test videos. Never accept arbitrary paths.
PROJECT_VIDEOS = {
    "ef-004-fused-demo": PROJECT_ROOT / "6_RESULTS" / "07_EVENT_FUSION" / "EF-004" / "fused_demo.mp4",
    "ef-003-integrated-demo": PROJECT_ROOT / "6_RESULTS" / "07_EVENT_FUSION" / "EF-003" / "integrated_demo.mp4",
    "ppe-005-three-stage-roi": PROJECT_ROOT / "6_RESULTS" / "03_PPE_DETECTION" / "PPE-005_THREE_STAGE_ROI" / "ppe_annotated.mp4",
    "ppe-004-hierarchical-roi": PROJECT_ROOT / "6_RESULTS" / "03_PPE_DETECTION" / "PPE-004_HIERARCHICAL_ROI" / "ppe_annotated.mp4",
    "ppe-003-separate-inference": PROJECT_ROOT / "6_RESULTS" / "03_PPE_DETECTION" / "PPE-003_SEPARATE_INFERENCE" / "ppe_annotated.mp4",
}
