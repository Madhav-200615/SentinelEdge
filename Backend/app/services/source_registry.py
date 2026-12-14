"""Persistent source identity registry (camera/site association).

Stores supervisor-configured camera/site identities for known project video
sources. This avoids inventing identity and allows multiple videos/jobs to
resolve to the same camera. Stored outside project tree.
"""
from __future__ import annotations

import json, os, tempfile, threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import HAZARD_ZONES_DIR, PROJECT_VIDEOS


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class SourceRegistry:
    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path else Path(HAZARD_ZONES_DIR) / "source_identities.json"
        self._lock = threading.RLock()

    def _load(self) -> dict[str, Any]:
        if not self.path.exists():
            return {"version": 1, "updated_at": None, "sources": {}}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("sources"), dict):
                data.setdefault("version", 1)
                return data
        except Exception:
            pass
        return {"version": 1, "updated_at": None, "sources": {}}

    def _save(self, data: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".srcid-", suffix=".tmp", dir=self.path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
        except Exception:
            try: os.unlink(tmp)
            except OSError: pass
            raise

    def list_identities(self) -> dict[str, dict[str, Any]]:
        with self._lock:
            data = self._load()
            sources = data.get("sources", {})
            # include known project videos with defaults (no invented identity beyond known video_id as camera? no - keep unresolved unless configured)
            out = {}
            for vid in PROJECT_VIDEOS.keys():
                cfg = sources.get(vid, {}) if isinstance(sources.get(vid), dict) else {}
                out[vid] = {
                    "video_id": vid,
                    "camera_id": (str(cfg.get("camera_id")).strip() if cfg.get("camera_id") else None),
                    "site_id": (str(cfg.get("site_id")).strip() if cfg.get("site_id") else None),
                    "label": (str(cfg.get("label")).strip() if cfg.get("label") else None),
                    "updated_at": cfg.get("updated_at"),
                }
            # include any extra configured non-project ids
            for k, cfg in sources.items():
                if k in out or not isinstance(cfg, dict):
                    continue
                out[k] = {
                    "video_id": k,
                    "camera_id": (str(cfg.get("camera_id")).strip() if cfg.get("camera_id") else None),
                    "site_id": (str(cfg.get("site_id")).strip() if cfg.get("site_id") else None),
                    "label": (str(cfg.get("label")).strip() if cfg.get("label") else None),
                    "updated_at": cfg.get("updated_at"),
                }
            return out

    def get(self, video_id: str) -> dict[str, Any]:
        return self.list_identities().get(video_id, {"video_id": video_id, "camera_id": None, "site_id": None, "label": None, "updated_at": None})

    def set(self, video_id: str, *, camera_id: str | None = None, site_id: str | None = None, label: str | None = None) -> dict[str, Any]:
        vid = str(video_id or "").strip()
        if not vid:
            raise ValueError("video_id is required")
        with self._lock:
            data = self._load()
            sources = data.setdefault("sources", {})
            entry = sources.get(vid, {}) if isinstance(sources.get(vid), dict) else {}
            if camera_id is not None:
                entry["camera_id"] = str(camera_id).strip() or None
            if site_id is not None:
                entry["site_id"] = str(site_id).strip() or None
            if label is not None:
                entry["label"] = str(label).strip() or None
            entry["updated_at"] = now_iso()
            sources[vid] = entry
            data["updated_at"] = entry["updated_at"]
            self._save(data)
        return self.get(vid)


registry = SourceRegistry()
