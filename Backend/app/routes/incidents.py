"""Incident management routes (Phase B5).

Backend-owned additive `/api/incidents/*` namespace. Existing endpoints and
contracts (events, risks, RAG, video, reports) are untouched.

Trust boundary: Phase B9 requires an authenticated supervisor session for this
namespace. The B5 audit contract still records the request-provided `actor_id` as
self-declared (`attribution="unverified"`) so historical semantics do not change.
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from app.services import incident_service
from app.schemas import IncidentListResponse
from app.services.incident_store import IncidentError

router = APIRouter(tags=["Incidents"])


class SyncRequest(BaseModel):
    source_run: Optional[str] = None
    min_level: Optional[str] = None


class AcknowledgeRequest(BaseModel):
    actor_id: Optional[str] = None
    note: Optional[str] = None


class StatusRequest(BaseModel):
    status: str
    reason: Optional[str] = None
    note: Optional[str] = None
    actor_id: Optional[str] = None


class ReasonRequest(BaseModel):
    reason: Optional[str] = None
    note: Optional[str] = None
    actor_id: Optional[str] = None


class NoteRequest(BaseModel):
    note: str
    actor_id: Optional[str] = None


def _run(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except IncidentError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)


@router.get("/incidents/source")
def incident_source():
    return incident_service.source_info()


@router.post("/incidents/sync")
def sync_incidents(request: Optional[SyncRequest] = None):
    body = request or SyncRequest()
    return _run(incident_service.sync, source_run=body.source_run, min_level=body.min_level)


@router.get("/incidents/stats")
def incident_stats():
    return _run(incident_service.stats)


@router.get("/incidents", response_model=IncidentListResponse)
def list_incidents(
    status: Optional[str] = None,
    risk_level: Optional[str] = None,
    worker_id: Optional[int] = None,
    source_run: Optional[str] = None,
    hazard_zone_inside: Optional[bool] = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    sort: str = Query("created_at"),
    order: str = Query("desc"),
):
    return _run(
        incident_service.list_incidents,
        status=status, risk_level=risk_level, worker_id=worker_id, source_run=source_run,
        hazard_zone_inside=hazard_zone_inside, limit=limit, offset=offset, sort=sort, order=order,
    )


@router.get("/incidents/{incident_id}")
def get_incident(incident_id: str):
    return _run(incident_service.get, incident_id)


@router.get("/incidents/{incident_id}/audit")
def incident_audit(incident_id: str, limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0)):
    return _run(incident_service.audit, incident_id, limit=limit, offset=offset)


@router.post("/incidents/{incident_id}/acknowledge")
def acknowledge_incident(incident_id: str, request: Optional[AcknowledgeRequest] = None):
    body = request or AcknowledgeRequest()
    return _run(incident_service.acknowledge, incident_id, actor_id=body.actor_id, note=body.note)


@router.post("/incidents/{incident_id}/status")
def change_status(incident_id: str, request: StatusRequest):
    target = str(request.status or "").strip().lower()
    handlers = {
        "acknowledged": incident_service.acknowledge,
        "investigating": incident_service.investigate,
    }
    if target in handlers:
        return _run(handlers[target], incident_id, actor_id=request.actor_id, note=request.note)
    if target == "resolved":
        return _run(incident_service.resolve, incident_id, reason=request.reason,
                    note=request.note, actor_id=request.actor_id)
    if target == "dismissed":
        return _run(incident_service.dismiss, incident_id, reason=request.reason,
                    note=request.note, actor_id=request.actor_id)
    raise HTTPException(
        status_code=422,
        detail=f"status must be one of {list(incident_service.VALID_STATUSES)}; "
               "use /reopen to return a resolved or dismissed incident to investigation.",
    )


@router.post("/incidents/{incident_id}/notes")
def add_note(incident_id: str, request: NoteRequest):
    return _run(incident_service.add_note, incident_id, note=request.note, actor_id=request.actor_id)


@router.post("/incidents/{incident_id}/resolve")
def resolve_incident(incident_id: str, request: ReasonRequest):
    return _run(incident_service.resolve, incident_id, reason=request.reason,
                note=request.note, actor_id=request.actor_id)


@router.post("/incidents/{incident_id}/dismiss")
def dismiss_incident(incident_id: str, request: ReasonRequest):
    return _run(incident_service.dismiss, incident_id, reason=request.reason,
                note=request.note, actor_id=request.actor_id)


@router.post("/incidents/{incident_id}/reopen")
def reopen_incident(incident_id: str, request: Optional[ReasonRequest] = None):
    body = request or ReasonRequest()
    return _run(incident_service.reopen, incident_id, reason=body.reason,
                note=body.note, actor_id=body.actor_id)
