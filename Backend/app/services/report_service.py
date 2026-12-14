"""Report generation + persistent report history (Phase B4).

Design:
  * Reports (metadata + artifacts) are stored one directory per report under
    REPORTS_DIR (default ``~/.cache/AI-SENTINEL/reports``), OUTSIDE the project
    tree, so canonical result artifacts are never written to.
  * History is a directory scan (`RPT-*/metadata.json`), so it survives restarts
    with no database (per the phase scope: no DB persistence).
  * Publication is atomic: artifacts + metadata are built in a temp directory
    and moved into place; a failure removes the partial directory.

Honesty rules:
  * Incident data comes from the existing RAG incident source where available,
    falling back to the same canonical risk-events file. The actual source is
    recorded in `data_source`.
  * Video-linked reports reference the actual stored job `result.json`. Live
    pose/hazard/fusion capability is only ever reported as the job reported it.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import threading
import uuid
from pathlib import Path
from typing import Optional

from app.config import (
    REPORT_FORMATS,
    REPORT_MAX_INCIDENTS,
    REPORT_MEDIA_TYPES,
    REPORT_PDF_MAX_ROWS,
    REPORTS_DIR,
)
from app.services import report_renderers
from app.services.video_jobs import now_iso, public_source

REPORT_ID_RE = re.compile(r"^RPT-[0-9A-F]{12}$")
ARTIFACT_EXT = {"json": ".json", "csv": ".csv", "pdf": ".pdf"}

LIMITATIONS = [
    "Only data actually present in the canonical risk dataset is included; no incident data is fabricated.",
    "Risk scores and levels come from the upstream RE-003 canonical engine and are never recalculated here.",
    "Existing RAG report columns/fields are preserved for JSON and CSV compatibility.",
]


class ReportError(Exception):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


class ReportStore:
    def __init__(self, reports_dir: Path = REPORTS_DIR):
        self.reports_dir = Path(reports_dir)
        self._lock = threading.RLock()

    def ensure(self) -> None:
        self.reports_dir.mkdir(parents=True, exist_ok=True)

    def report_dir(self, report_id: str) -> Path:
        return self.reports_dir / report_id

    def metadata_path(self, report_id: str) -> Path:
        return self.report_dir(report_id) / "metadata.json"

    @staticmethod
    def is_valid_id(report_id: str) -> bool:
        return bool(report_id and REPORT_ID_RE.match(report_id))

    @staticmethod
    def _public(data: dict) -> dict:
        public = dict(data)
        video_job = public.get("video_job")
        if isinstance(video_job, dict):
            video_job = dict(video_job)
            video_job["source"] = public_source(video_job.get("source"))
            public["video_job"] = video_job
        return public

    def _scan(self, format: Optional[str] = None,
              video_job_id: Optional[str] = None) -> list[dict]:
        self.reports_dir.mkdir(parents=True, exist_ok=True)
        out = []
        for meta in self.reports_dir.glob("RPT-*/metadata.json"):
            try:
                data = json.loads(meta.read_text(encoding="utf-8"))
            except Exception:
                continue
            if format and data.get("format") != format:
                continue
            if video_job_id and (data.get("filters") or {}).get("video_job_id") != video_job_id:
                continue
            out.append(self._public(data))
        out.sort(key=lambda d: d.get("created_at", ""), reverse=True)
        return out

    def list(self, limit: int = 50, format: Optional[str] = None,
             video_job_id: Optional[str] = None) -> list[dict]:
        return self._scan(format=format, video_job_id=video_job_id)[:limit]

    def list_page(self, limit: int = 50, offset: int = 0, format: Optional[str] = None,
                  video_job_id: Optional[str] = None) -> tuple[list[dict], int]:
        reports = self._scan(format=format, video_job_id=video_job_id)
        return reports[offset:offset + limit], len(reports)

    def get(self, report_id: str) -> Optional[dict]:
        if not self.is_valid_id(report_id):
            return None
        path = self.metadata_path(report_id)
        if not path.exists():
            return None
        try:
            return self._public(json.loads(path.read_text(encoding="utf-8")))
        except Exception:
            return None

    def artifact_path(self, report_id: str) -> Optional[Path]:
        meta = self.get(report_id)
        if meta is None:
            return None
        name = (meta.get("file") or {}).get("name")
        if not name or Path(name).name != name:
            return None
        base = self.report_dir(report_id).resolve()
        candidate = (base / name).resolve()
        if candidate.parent != base:
            return None
        return candidate if candidate.exists() else None

    def delete(self, report_id: str) -> bool:
        if not self.is_valid_id(report_id):
            return False
        target = self.report_dir(report_id)
        if not target.exists():
            return False
        shutil.rmtree(target, ignore_errors=True)
        return not target.exists()


store = ReportStore()


# --------------------------------------------------------------------- data
def _normalize_backend_event(event: dict) -> dict:
    hazard = event.get("hazard_zone")
    return {
        "frame_id": int(event.get("frame_id", 0)),
        "worker_id": int(event.get("worker_id", (event.get("worker") or {}).get("worker_id", 0))),
        "risk_score": event.get("risk_score"),
        "risk_level": str(
            event.get("risk_level") or (event.get("risk") or {}).get("level") or "UNKNOWN"
        ).upper(),
        "risk_reasons": list(event.get("risk_reasons") or ([event["reason"]] if event.get("reason") else [])),
        "evidence": list(event.get("evidence") or []),
        "hazard_zone": hazard if isinstance(hazard, dict) else None,
    }


def _filter_infos(records: list[dict], worker_id, risk_level, limit) -> list[dict]:
    out = []
    for d in records:
        if worker_id is not None and d.get("worker_id") != worker_id:
            continue
        if risk_level is not None and str(d.get("risk_level", "")).upper() != risk_level.upper():
            continue
        out.append(d)
    return out[:limit]


def collect_incidents(worker_id, risk_level, limit) -> tuple[list[dict], str]:
    """Returns (incidents, data_source). Never fabricates values."""
    # 1. Reuse the in-process RAG engine (matches the existing RAG report exactly).
    try:
        from app.routes import rag as rag_gateway

        engine = getattr(rag_gateway, "_engine", None)
        mod = getattr(rag_gateway, "_rag_module", None)
        if engine is not None and mod is not None:
            query = mod.IncidentSearchQuery(worker_id=worker_id, risk_level=risk_level, limit=limit)
            records = engine.retriever.search_incidents(query)
            return [r.model_dump() for r in records], "rag_engine.retriever.search_incidents"
    except Exception:
        pass

    # 2. Reuse the RAG incident loader directly (same source; no Chroma/LLM needed).
    try:
        from app.routes import rag as _ensure_path  # noqa: F401 - ensures RAG_DIR on sys.path

        import ingestion  # type: ignore  # RAG module

        records = [r.model_dump() for r in ingestion.load_incidents()]
        return _filter_infos(records, worker_id, risk_level, limit), "rag_ingestion.load_incidents"
    except Exception:
        pass

    # 3. Validated canonical fallback: backend reader over the same risk_events.json.
    try:
        from app.config import RISK_EVENTS_FILE
        from app.services import data_service

        raw = data_service.read_json(RISK_EVENTS_FILE)
        records = [_normalize_backend_event(e) for e in data_service.extract_events(raw)]
        return _filter_infos(records, worker_id, risk_level, limit), "backend_risk_events"
    except Exception:
        raise ReportError(503, "DATA_SOURCE_UNAVAILABLE", "No incident data source is available.")


def resolve_video_job(video_job_id: str) -> tuple[dict, dict]:
    """Validates a video job and returns (reference_metadata, full_result_or_empty)."""
    from app.services import video_jobs

    job = video_jobs.store.get(video_job_id)
    if job is None:
        raise ReportError(404, "VIDEO_JOB_NOT_FOUND", f"Video job '{video_job_id}' was not found.")
    if job.get("status") != "completed":
        raise ReportError(
            409, "VIDEO_JOB_NOT_COMPLETED",
            f"Video job '{video_job_id}' is '{job.get('status')}', not completed.",
        )

    result: dict = {}
    try:
        path = video_jobs.store.result_path(video_job_id)
        if path.exists():
            result = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        result = {}

    reference = {
        "job_id": job["job_id"],
        "status": job["status"],
        "source": public_source(job.get("source")),
        "video": job.get("video") or result.get("video"),
        "summary": result.get("summary"),
        "components": result.get("components") or job.get("components"),
        "risk_model": result.get("risk_model") or job.get("risk_model"),
        "evidence": result.get("evidence"),
        "hazard_zones": result.get("hazard_zones"),
        "intrusions": result.get("intrusions"),
        "result_available": bool(result),
    }
    return reference, result


def _risk_distribution(incidents: list[dict]) -> dict:
    dist = {"LOW": 0, "MEDIUM": 0, "HIGH": 0, "CRITICAL": 0}
    for inc in incidents:
        level = str(inc.get("risk_level", "")).upper()
        if level in dist:
            dist[level] += 1
    return dist


def _build_links(report_id: str) -> dict:
    base = f"/api/reports/{report_id}"
    return {"self": base, "content": f"{base}/content", "download": f"{base}/download"}


def generate_report(
    *,
    title: str,
    format: str,
    worker_id: Optional[int],
    risk_level: Optional[str],
    video_job_id: Optional[str],
) -> dict:
    fmt = str(format).lower()
    if fmt not in REPORT_FORMATS:
        raise ReportError(422, "INVALID_FORMAT", f"format must be one of {list(REPORT_FORMATS)}.")

    video_ref = None
    if video_job_id:
        video_ref, _ = resolve_video_job(video_job_id)

    incidents, data_source = collect_incidents(worker_id, risk_level, REPORT_MAX_INCIDENTS)

    limitations = list(LIMITATIONS)
    if video_ref is not None:
        limitations.append(
            "Video section reflects only the linked job's actual stored result.json; "
            "pose estimation, hazard-zone detection, and event fusion are reported as the job result states them."
        )

    report_id = "RPT-" + uuid.uuid4().hex[:12].upper()
    generated_at = now_iso()
    counts = {
        "total_incidents": len(incidents),
        "risk_distribution": _risk_distribution(incidents),
        "video_linked": video_ref is not None,
    }

    content = {
        "report_id": report_id,
        "title": title,
        "format": fmt,
        "generated_at": generated_at,
        "generator": "AI-SENTINEL Report Center (Phase B4)",
        "data_source": data_source,
        "filters": {
            "worker_id": worker_id,
            "risk_level": risk_level,
            "video_job_id": video_job_id,
        },
        "counts": counts,
        "limitations": limitations,
        "incidents": incidents,
        "video_job": video_ref,
    }

    if fmt == "json":
        artifact = report_renderers.render_json_bytes(content)
    elif fmt == "csv":
        artifact = report_renderers.render_csv_bytes(incidents)
    else:
        artifact = report_renderers.render_pdf_bytes(content, max_rows=REPORT_PDF_MAX_ROWS)

    filename = f"report{ARTIFACT_EXT[fmt]}"
    metadata = {
        "report_id": report_id,
        "status": "completed",
        "created_at": generated_at,
        "title": title,
        "format": fmt,
        "data_source": data_source,
        "filters": content["filters"],
        "counts": counts,
        "file": {
            "name": filename,
            "bytes": len(artifact),
            "sha256": hashlib.sha256(artifact).hexdigest(),
            "media_type": REPORT_MEDIA_TYPES[fmt],
        },
        "video_job": video_ref,
        "limitations": limitations,
        "links": _build_links(report_id),
    }

    _publish(report_id, filename, artifact, metadata)
    return metadata


def _publish(report_id: str, filename: str, artifact: bytes, metadata: dict) -> None:
    store.reports_dir.mkdir(parents=True, exist_ok=True)
    tmp = store.reports_dir / f"tmp-{uuid.uuid4().hex}"
    tmp.mkdir()
    try:
        (tmp / filename).write_bytes(artifact)
        (tmp / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        os.replace(tmp, store.report_dir(report_id))
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        raise


def read_artifact_json(report_id: str) -> Optional[dict]:
    path = store.artifact_path(report_id)
    if path is None:
        return None
    content = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(content, dict):
        video_job = content.get("video_job")
        if isinstance(video_job, dict):
            video_job = dict(video_job)
            video_job["source"] = public_source(video_job.get("source"))
            content["video_job"] = video_job
    return content
