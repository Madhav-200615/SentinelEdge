from fastapi import APIRouter
from app.services.data_service import get_events, get_workers, load_summary

router = APIRouter(tags=["Summary"])

@router.get("/summary")
def summary():
    events = get_events()
    counts = {"LOW":0,"MEDIUM":0,"HIGH":0,"CRITICAL":0}
    for e in events:
        if e.get("risk_level") in counts:
            counts[e["risk_level"]] += 1
    return {"total_events":len(events), "unique_workers":len(get_workers()),
            "risk_distribution":counts, "generated_summary":load_summary()}
