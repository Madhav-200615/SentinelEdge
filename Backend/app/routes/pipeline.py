from fastapi import APIRouter, HTTPException, Query
from app.config import FUSED_EVENTS_FILE, HAZARD_FILE, POSE_FILE, TRACKING_FILE
from app.services.data_service import extract_events, read_json

router = APIRouter(tags=["Pipeline"])

COMPONENTS = {
    "worker_tracking": TRACKING_FILE,
    "pose_estimation": POSE_FILE,
    "hazard_zone": HAZARD_FILE,
    "event_fusion": FUSED_EVENTS_FILE,
}


@router.get("/pipeline/status")
def pipeline_status():
    return {
        "canonical_contract": "EF-004 -> RE-003",
        "components": {name: {"available": path.exists(), "path": str(path)} for name, path in COMPONENTS.items()},
        "semantics": {
            "ppe_uncertainty": "INSUFFICIENT_EVIDENCE is not MISSING",
            "hazard_zone": "HZ-001 is a diagnostic polygon, not a calibrated factory zone",
            "tracking": "worker IDs are run-specific and must not be compared across independent runs",
        },
    }


@router.get("/pipeline/events")
def pipeline_events(limit: int = Query(100, ge=1, le=5000)):
    if not FUSED_EVENTS_FILE.exists():
        raise HTTPException(status_code=404, detail="EF-004 fused_events.json not found")
    events = extract_events(read_json(FUSED_EVENTS_FILE))
    return {"count": len(events), "events": events[:limit], "source": str(FUSED_EVENTS_FILE)}
