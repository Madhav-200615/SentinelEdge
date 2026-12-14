import json
from pathlib import Path
from typing import Any

from app.config import RISK_EVENTS_FILE, RISK_SUMMARY_FILE

def read_json(path: Path) -> Any:
    if not path.exists():
        raise FileNotFoundError(
            f"Data file not found: {path}. Set AI_SENTINEL_RESULTS_DIR to your RE-003 folder."
        )
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)

def extract_events(data: Any) -> list[dict]:
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    if isinstance(data, dict):
        for key in ("events", "risk_events", "fused_events", "integrated_events",
                    "observations", "data"):
            if isinstance(data.get(key), list):
                return [x for x in data[key] if isinstance(x, dict)]
        values = list(data.values())
        if values and all(isinstance(x, dict) for x in values):
            return values
        result = []
        for value in values:
            result.extend(extract_events(value))
        return result
    return []

def load_events() -> list[dict]:
    return extract_events(read_json(RISK_EVENTS_FILE))

def load_summary() -> dict:
    data = read_json(RISK_SUMMARY_FILE)
    return data if isinstance(data, dict) else {"data": data}

def normalize(event: dict) -> dict:
    out = dict(event)
    out["worker_id"] = event.get("worker_id", event.get("worker", {}).get("worker_id"))
    risk = event.get("risk", {})
    out["risk_level"] = str(event.get("risk_level") or risk.get("level")
                            or event.get("level") or "UNKNOWN").upper()
    return out

def get_events() -> list[dict]:
    return [normalize(e) for e in load_events()]

def get_workers() -> list[dict]:
    groups = {}
    for e in get_events():
        wid = e.get("worker_id")
        key = str(wid)
        if key not in groups:
            groups[key] = {"worker_id": wid, "event_count": 0,
                           "risk_counts": {"LOW":0,"MEDIUM":0,"HIGH":0,"CRITICAL":0},
                           "latest_event": e}
        groups[key]["event_count"] += 1
        level = e.get("risk_level")
        if level in groups[key]["risk_counts"]:
            groups[key]["risk_counts"][level] += 1
        groups[key]["latest_event"] = e
    return list(groups.values())

def get_worker(worker_id: str):
    events = [e for e in get_events() if str(e.get("worker_id")) == str(worker_id)]
    if not events:
        return None
    counts = {"LOW":0,"MEDIUM":0,"HIGH":0,"CRITICAL":0}
    for e in events:
        if e["risk_level"] in counts:
            counts[e["risk_level"]] += 1
    return {"worker_id": events[0].get("worker_id"), "event_count": len(events),
            "risk_counts": counts, "events": events}
