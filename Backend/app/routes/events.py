from fastapi import APIRouter, Query
from app.services.data_service import get_events

router = APIRouter(tags=["Events"])

@router.get("/events")
def events(limit: int = Query(100, ge=1, le=5000), worker_id: str | None = None):
    data = get_events()
    if worker_id is not None:
        data = [e for e in data if str(e.get("worker_id")) == worker_id]
    return {"count": len(data), "events": data[:limit]}
