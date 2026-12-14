import os
import tempfile

_ISOLATION = tempfile.mkdtemp(prefix="ai_sentinel_b9_tests_")
os.environ.setdefault("AI_SENTINEL_RUNTIME_DIR", os.path.join(_ISOLATION, "runtime"))
os.environ.setdefault("AI_SENTINEL_JOBS_DIR", os.path.join(_ISOLATION, "runtime", "video_jobs"))
os.environ.setdefault("AI_SENTINEL_ZONES_DIR", os.path.join(_ISOLATION, "runtime", "hazard_zones"))
os.environ.setdefault("AI_SENTINEL_REPORTS_DIR", os.path.join(_ISOLATION, "runtime", "reports"))
os.environ.setdefault("AI_SENTINEL_INCIDENTS_DB", os.path.join(_ISOLATION, "runtime", "incidents", "incidents.sqlite3"))
os.environ.setdefault("AI_SENTINEL_BACKUPS_DIR", os.path.join(_ISOLATION, "runtime", "backups"))
os.environ.setdefault("AI_SENTINEL_CHROMA_DIR", os.path.join(_ISOLATION, "chroma"))
os.environ["AI_SENTINEL_AUTH_DISABLED"] = "1"
os.environ["AI_SENTINEL_RATE_LIMIT_DISABLED"] = "1"
