from fastapi import APIRouter, Query
from app.services.data_service import get_events

router = APIRouter(tags=["Risks"])

@router.get("/risks")
def risks(level: str | None = Query(None), limit: int = Query(100, ge=1, le=5000)):
    data = get_events()
    if level:
        level = level.upper()
        data = [e for e in data if e.get("risk_level") == level]
    return {"count": len(data), "risk_level": level, "events": data[:limit]}
