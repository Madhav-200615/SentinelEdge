"""Incident management service (Phase B5).

Bridges canonical source events and the persistent incident store, and enforces
the incident lifecycle + validation rules. No fabricated data: incidents are
derived only from the canonical risk-events artifact, and every state change is
recorded in the append-only audit trail.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Optional

from app.config import (
    INCIDENT_MAX_SYNC,
    INCIDENT_MIN_LEVEL,
    INCIDENT_SOURCE_RUN,
    PROJECT_ROOT,
    RISK_EVENTS_FILE,
)
from app.services import data_service
from app.services.incident_store import IncidentError, IncidentStore, now_iso, store

VALID_STATUSES = ("new", "acknowledged", "investigating", "resolved", "dismissed")
_LEVEL_RANK = {"LOW": 0, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}

MAX_ACTOR_ID = 64
MAX_NOTE = 2000
MAX_REASON = 2000


# --------------------------------------------------------------------- ids
def incident_id_for(source_run: str, frame_id: int, worker_id: int) -> str:
    digest = hashlib.sha256(f"{source_run}:{frame_id}:{worker_id}".encode("utf-8")).hexdigest()
    return "INC-" + digest[:12].upper()


# --------------------------------------------------------------- validation
def _clean_text(value, field, max_len, required=False):
    if value is None:
        if required:
            raise IncidentError(422, "MISSING_FIELD", f"{field} is required.")
        return None
    text = str(value).strip()
    if not text:
        if required:
            raise IncidentError(422, "MISSING_FIELD", f"{field} must not be empty.")
        return None
    if len(text) > max_len:
        raise IncidentError(422, "FIELD_TOO_LONG", f"{field} must be at most {max_len} characters.")
    return text


# ------------------------------------------------------------------ source
def _source_file_label(path: Path) -> str:
    try:
        return path.relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return str(path)


def _eligible(event: dict, min_rank: Optional[int]) -> bool:
    score = event.get("risk_score")
    evidence = event.get("evidence") or []
    if not ((isinstance(score, (int, float)) and score > 0) or evidence):
        return False
    if min_rank is not None:
        level = str(event.get("risk_level", "")).upper()
        if _LEVEL_RANK.get(level, -1) < min_rank:
            return False
    return True


def _normalize(event: dict, run: str, label: str, source_sha256: str) -> dict:
    frame_id = int(event.get("frame_id", 0))
    worker_id = int(event.get("worker_id", 0))
    hz = event.get("hazard_zone")
    return {
        "incident_id": incident_id_for(run, frame_id, worker_id),
        "source_run": run,
        "source_file": label,
        "frame_id": frame_id,
        "worker_id": worker_id,
        "risk_score": event.get("risk_score"),
        "risk_level": str(event.get("risk_level", "UNKNOWN")).upper(),
        "risk_reasons": list(event.get("risk_reasons") or []),
        "evidence": list(event.get("evidence") or []),
        "ppe_source": event.get("ppe_source"),
        "hazard_zone_inside": (None if not isinstance(hz, dict) else int(bool(hz.get("inside")))),
        "observation": {
            "worker": event.get("worker"),
            "ppe": event.get("ppe"),
            "pose": event.get("pose"),
            "hazard_zone": hz if isinstance(hz, dict) else None,
        },
        "created_at": now_iso(),
        "source_sha256": source_sha256,
    }


def sync(*, source_run: Optional[str] = None, min_level: Optional[str] = None,
         st: Optional[IncidentStore] = None) -> dict:
    """Idempotently ingest eligible canonical risk events as incidents.

    Never mutates or deletes an existing incident. Missing source raises 503 and
    leaves stored incidents untouched.
    """
    st = st or store
    run = source_run or INCIDENT_SOURCE_RUN

    level = (min_level or INCIDENT_MIN_LEVEL)
    min_rank = None
    if level:
        level = str(level).upper()
        if level not in _LEVEL_RANK:
            raise IncidentError(422, "INVALID_MIN_LEVEL", f"min_level must be one of {list(_LEVEL_RANK)}.")
        min_rank = _LEVEL_RANK[level]

    src_path = Path(RISK_EVENTS_FILE)
    if not src_path.exists():
        raise IncidentError(503, "SOURCE_UNAVAILABLE", f"Canonical risk events file not found: {src_path}")

    raw = data_service.read_json(src_path)
    events = data_service.extract_events(raw)
    source_sha256 = hashlib.sha256(src_path.read_bytes()).hexdigest()
    label = _source_file_label(src_path)

    records = [
        _normalize(event, run, label, source_sha256)
        for event in events
        if isinstance(event, dict) and _eligible(event, min_rank)
    ]
    eligible = len(records)
    if INCIDENT_MAX_SYNC and INCIDENT_MAX_SYNC > 0:
        records = records[:INCIDENT_MAX_SYNC]

    result = st.insert_incidents(records)
    return {
        "source_run": run,
        "source_file": label,
        "source_sha256": source_sha256,
        "scanned": len(events),
        "eligible": eligible,
        "inserted": result["inserted"],
        "existing": result["existing"],
    }


def source_info() -> dict:
    path = Path(RISK_EVENTS_FILE)
    return {
        "source_run": INCIDENT_SOURCE_RUN,
        "source_file": _source_file_label(path),
        "exists": path.exists(),
        "min_level": INCIDENT_MIN_LEVEL,
        "max_sync": INCIDENT_MAX_SYNC,
    }


# --------------------------------------------------------------- lifecycle
def get(incident_id: str, st: Optional[IncidentStore] = None) -> dict:
    st = st or store
    incident = st.get(incident_id)
    if incident is None:
        raise IncidentError(404, "INCIDENT_NOT_FOUND", f"Incident '{incident_id}' was not found.")
    return incident


def list_incidents(*, status=None, risk_level=None, worker_id=None, source_run=None,
                   hazard_zone_inside=None, limit=50, offset=0, sort="created_at",
                   order="desc", st: Optional[IncidentStore] = None) -> dict:
    st = st or store
    if status and status not in VALID_STATUSES:
        raise IncidentError(422, "INVALID_STATUS", f"status must be one of {list(VALID_STATUSES)}.")
    if risk_level and risk_level not in _LEVEL_RANK:
        raise IncidentError(422, "INVALID_RISK_LEVEL", f"risk_level must be one of {list(_LEVEL_RANK)}.")
    incidents, total = st.list(
        status=status, risk_level=risk_level, worker_id=worker_id, source_run=source_run,
        hazard_zone_inside=hazard_zone_inside, limit=limit, offset=offset, sort=sort, order=order,
    )
    return {"count": len(incidents), "total": total, "limit": limit, "offset": offset, "incidents": incidents}


def stats(st: Optional[IncidentStore] = None) -> dict:
    return (st or store).stats()


def audit(incident_id: str, limit=50, offset=0, st: Optional[IncidentStore] = None) -> dict:
    st = st or store
    if st.get(incident_id) is None:
        raise IncidentError(404, "INCIDENT_NOT_FOUND", f"Incident '{incident_id}' was not found.")
    entries, total = st.audit(incident_id, limit=limit, offset=offset)
    return {"incident_id": incident_id, "count": len(entries), "total": total,
            "limit": limit, "offset": offset, "entries": entries}


def _apply(incident_id, *, target, action, allowed_from, reason=None, note=None,
           actor_id=None, require_reason=False, st: Optional[IncidentStore] = None):
    st = st or store
    actor = _clean_text(actor_id, "actor_id", MAX_ACTOR_ID)
    note = _clean_text(note, "note", MAX_NOTE)
    reason = _clean_text(reason, "reason", MAX_REASON, required=require_reason)
    incident, changed = st.transition(
        incident_id, target=target, action=action, allowed_from=allowed_from,
        reason=reason, note=note, actor_id=actor, require_reason=require_reason,
    )
    if incident is None:
        raise IncidentError(404, "INCIDENT_NOT_FOUND", f"Incident '{incident_id}' was not found.")
    return {**incident, "changed": changed}


def acknowledge(incident_id, *, actor_id=None, note=None, st=None):
    return _apply(incident_id, target="acknowledged", action="ACKNOWLEDGED",
                  allowed_from=("new",), note=note, actor_id=actor_id, st=st)


def investigate(incident_id, *, actor_id=None, note=None, st=None):
    return _apply(incident_id, target="investigating", action="STATUS_CHANGED",
                  allowed_from=("new", "acknowledged"), note=note, actor_id=actor_id, st=st)


def resolve(incident_id, *, reason, actor_id=None, note=None, st=None):
    return _apply(incident_id, target="resolved", action="RESOLVED",
                  allowed_from=("acknowledged", "investigating"),
                  reason=reason, note=note, actor_id=actor_id, require_reason=True, st=st)


def dismiss(incident_id, *, reason, actor_id=None, note=None, st=None):
    return _apply(incident_id, target="dismissed", action="DISMISSED",
                  allowed_from=("new", "acknowledged", "investigating"),
                  reason=reason, note=note, actor_id=actor_id, require_reason=True, st=st)


def reopen(incident_id, *, reason=None, actor_id=None, note=None, st=None):
    return _apply(incident_id, target="investigating", action="REOPENED",
                  allowed_from=("resolved", "dismissed"),
                  reason=reason, note=note, actor_id=actor_id, st=st)


def add_note(incident_id, *, note, actor_id=None, st=None):
    st = st or store
    note = _clean_text(note, "note", MAX_NOTE, required=True)
    actor = _clean_text(actor_id, "actor_id", MAX_ACTOR_ID)
    incident = st.add_note(incident_id, note=note, actor_id=actor)
    if incident is None:
        raise IncidentError(404, "INCIDENT_NOT_FOUND", f"Incident '{incident_id}' was not found.")
    return incident
