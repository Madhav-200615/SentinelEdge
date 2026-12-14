"""AI-SENTINEL API contract regression tests.

Freezes the existing response contracts for the core backend endpoints plus
the mounted RAG routes. Assertions target structure, field presence, and
types rather than volatile exact values.

These tests are additive: they must never change an endpoint response.
If an endpoint contract changes, update THIS file to reflect the new
(backward-compatible) contract, not the other way around.

ChromaDB isolation: this module forces an isolated temporary ChromaDB
directory before importing the app, so the project ChromaDB and the
user-local cache are never modified.
"""

import io
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault(
    "AI_SENTINEL_CHROMA_DIR", tempfile.mkdtemp(prefix="ai_sentinel_contract_chroma_")
)

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402

from app.main import app  # noqa: E402

client = TestClient(app)

RISK_LEVELS = {"LOW", "MEDIUM", "HIGH", "CRITICAL"}
PPE_ITEMS = {"helmet", "safety_vest", "gloves", "safety_glasses", "shoes"}


def make_jpeg_bytes(size=(256, 256), color=(120, 120, 120)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="JPEG")
    return buf.getvalue()


# --------------------------------------------------------------------------- #
# Root and health
# --------------------------------------------------------------------------- #

def test_root_endpoint():
    res = client.get("/")
    assert res.status_code == 200
    body = res.json()
    assert body["project"] == "AI Sentinel"
    assert body["status"] == "running"
    assert isinstance(body["version"], str)
    for key in ("docs", "analysis", "rag_copilot"):
        assert key in body


def test_health_endpoint():
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["service"] == "AI Sentinel Backend"
    assert isinstance(body["risk_events_file_exists"], bool)
    assert isinstance(body["risk_summary_file_exists"], bool)
    assert body["risk_events_file_exists"] is True
    assert body["risk_summary_file_exists"] is True


# --------------------------------------------------------------------------- #
# Summary
# --------------------------------------------------------------------------- #

def test_summary_structure():
    res = client.get("/api/summary")
    assert res.status_code == 200
    body = res.json()
    assert isinstance(body["total_events"], int) and body["total_events"] > 0
    assert isinstance(body["unique_workers"], int) and body["unique_workers"] > 0
    dist = body["risk_distribution"]
    assert isinstance(dist, dict)
    for level in RISK_LEVELS:
        assert level in dist and isinstance(dist[level], int)
    assert isinstance(body["generated_summary"], dict)
    assert isinstance(body["generated_summary"].get("average_risk_score"), (int, float))


# --------------------------------------------------------------------------- #
# Events
# --------------------------------------------------------------------------- #

def assert_event_shape(event: dict) -> None:
    assert isinstance(event["frame_id"], int)
    assert "worker_id" in event
    assert isinstance(event["risk_score"], int)
    assert event["risk_level"].upper() in RISK_LEVELS | {"UNKNOWN"}
    assert isinstance(event["risk_reasons"], list)
    assert isinstance(event["evidence"], list)
    assert isinstance(event["ppe"], dict)
    for item in PPE_ITEMS:
        p = event["ppe"][item]
        assert isinstance(p["detected"], bool)
        assert isinstance(p["confidence"], (int, float))
        assert isinstance(p["status"], str)
    assert isinstance(event["pose"], dict)
    assert isinstance(event["pose"].get("keypoints_available"), bool)
    hz = event.get("hazard_zone")
    assert isinstance(hz, dict)
    assert isinstance(hz.get("inside"), bool)
    assert isinstance(hz.get("reference_point"), list) or hz.get("reference_point") is None


def test_events_loaded():
    res = client.get("/api/events")
    assert res.status_code == 200
    body = res.json()
    assert isinstance(body["count"], int) and body["count"] > 0
    assert isinstance(body["events"], list)
    assert len(body["events"]) >= 1
    for event in body["events"]:
        assert_event_shape(event)


def test_events_limit_respected():
    res = client.get("/api/events?limit=5")
    assert res.status_code == 200
    assert len(res.json()["events"]) <= 5


def test_events_filter_by_worker():
    res = client.get("/api/events?worker_id=1&limit=50")
    assert res.status_code == 200
    body = res.json()
    assert body["count"] > 0
    for event in body["events"]:
        assert str(event.get("worker_id")) == "1"


def test_events_reject_invalid_limit():
    res = client.get("/api/events?limit=-1")
    assert res.status_code == 422


# --------------------------------------------------------------------------- #
# Risks
# --------------------------------------------------------------------------- #

def test_risks_level_filter():
    res = client.get("/api/risks?level=HIGH&limit=100")
    assert res.status_code == 200
    body = res.json()
    assert body["count"] > 0
    for event in body["events"]:
        assert event["risk_level"] == "HIGH"


def test_risks_unknown_level_is_empty_but_valid():
    res = client.get("/api/risks?level=DOESNOTEXIST&limit=10")
    assert res.status_code == 200
    body = res.json()
    assert body["count"] == 0
    assert body["events"] == []


# --------------------------------------------------------------------------- #
# Workers
# --------------------------------------------------------------------------- #

def test_workers_list_structure():
    res = client.get("/api/workers")
    assert res.status_code == 200
    body = res.json()
    assert isinstance(body["count"], int) and body["count"] > 0
    workers = body["workers"]
    assert isinstance(workers, list) and len(workers) == body["count"]
    for worker in workers:
        assert "worker_id" in worker
        assert isinstance(worker["event_count"], int)
        assert isinstance(worker["risk_counts"], dict)
        for level in RISK_LEVELS:
            assert level in worker["risk_counts"]
        assert isinstance(worker["latest_event"], dict)


def test_worker_detail_structure():
    first = client.get("/api/workers").json()["workers"][0]["worker_id"]
    res = client.get(f"/api/workers/{first}")
    assert res.status_code == 200
    body = res.json()
    assert str(body["worker_id"]) == str(first)
    assert isinstance(body["event_count"], int) and body["event_count"] > 0
    assert isinstance(body["risk_counts"], dict)
    assert isinstance(body["events"], list) and len(body["events"]) > 0
    for event in body["events"]:
        assert_event_shape(event)


def test_worker_detail_missing_returns_404():
    res = client.get("/api/workers/non_existent_worker_99999")
    assert res.status_code == 404
    assert isinstance(res.json().get("detail"), str)


# --------------------------------------------------------------------------- #
# Image analysis
# --------------------------------------------------------------------------- #

def test_analysis_status_structure():
    res = client.get("/api/analysis/status")
    assert res.status_code == 200
    body = res.json()
    assert isinstance(body["model_path"], str)
    assert isinstance(body["model_exists"], bool)
    assert isinstance(body["model_loaded"], bool)
    assert body["model_error"] is None or isinstance(body["model_error"], str)


def test_analyze_valid_image():
    res = client.post(
        "/api/analyze",
        files={"file": ("frame.jpg", make_jpeg_bytes(), "image/jpeg")},
        data={"source": "test"},
    )
    assert res.status_code == 200
    body = res.json()
    assert "analysis_id" in body and isinstance(body["analysis_id"], str)
    assert isinstance(body["worker_count"], int)
    assert isinstance(body["detections"], list)
    assert isinstance(body["image"]["width"], int)
    assert isinstance(body["image"]["height"], int)
    assert isinstance(body["ppe"], dict)
    for item in PPE_ITEMS:
        assert item in body["ppe"]
    assert isinstance(body["missing_ppe"], list)
    assert isinstance(body["risk_score"], int)
    assert body["risk_level"] in RISK_LEVELS | {"UNKNOWN"}
    assert isinstance(body["risk_reasons"], list)
    assert isinstance(body["limitations"], list)
    assert isinstance(body["model_status"], str)


def test_analyze_rejects_non_image_mime():
    res = client.post(
        "/api/analyze", files={"file": ("data.txt", b"hello", "text/plain")}
    )
    assert res.status_code == 415


def test_analyze_rejects_empty_file():
    res = client.post(
        "/api/analyze", files={"file": ("empty.jpg", b"", "image/jpeg")}
    )
    assert res.status_code == 400


def test_analyze_rejects_oversized_file():
    big = b"\xff" * (16 * 1024 * 1024)
    res = client.post(
        "/api/analyze", files={"file": ("big.jpg", big, "image/jpeg")}
    )
    assert res.status_code == 413


def test_analyze_rejects_invalid_image_content():
    res = client.post(
        "/api/analyze", files={"file": ("bad.jpg", b"not a real image", "image/jpeg")}
    )
    assert res.status_code == 422


# --------------------------------------------------------------------------- #
# Pipeline
# --------------------------------------------------------------------------- #

def test_pipeline_status_structure():
    res = client.get("/api/pipeline/status")
    assert res.status_code == 200
    body = res.json()
    assert isinstance(body["canonical_contract"], str)
    components = body["components"]
    for name in ("worker_tracking", "pose_estimation", "hazard_zone", "event_fusion"):
        assert name in components
        assert isinstance(components[name]["available"], bool)
        assert isinstance(components[name]["path"], str)
    assert isinstance(body["semantics"], dict)
    for key in ("ppe_uncertainty", "hazard_zone", "tracking"):
        assert key in body["semantics"]


def test_pipeline_events_structure():
    res = client.get("/api/pipeline/events?limit=50")
    assert res.status_code == 200
    body = res.json()
    assert isinstance(body["count"], int) and body["count"] > 0
    assert isinstance(body["source"], str)
    events = body["events"]
    assert isinstance(events, list) and len(events) >= 1
    for event in events:
        assert isinstance(event["frame_id"], int)
        assert "worker_id" in event
        worker = event["worker"]
        assert isinstance(worker["bbox"], list) and len(worker["bbox"]) == 4
        assert isinstance(worker["confidence"], (int, float))
        assert isinstance(event["ppe"], dict)
        assert isinstance(event["pose"], dict)
        assert isinstance(event["hazard_zone"], dict)


# --------------------------------------------------------------------------- #
# RAG readiness and mounted routes
# --------------------------------------------------------------------------- #

def test_rag_status_readiness_fields():
    res = client.get("/api/rag/status")
    assert res.status_code == 200
    body = res.json()
    # pre-existing fields preserved
    assert "gateway" in body
    assert "embedded_available" in body
    assert "embedded_error" in body
    assert "rag_source_path" in body
    # additive readiness fields
    assert isinstance(body["router_mounted"], bool)
    assert isinstance(body["retrieval_available"], bool)
    assert body["retrieval_mode"] in {None, "dense_chroma", "lexical_fallback"}
    assert isinstance(body["llm_available"], bool)
    assert isinstance(body["retrieval_only_fallback"], bool)
    assert isinstance(body["capabilities"], list)
    assert "rag/status" in body["capabilities"]
    # status must never imply a mounted router when it is absent
    if body["router_mounted"]:
        assert body["retrieval_available"] is True
        for cap in ("rag/ask", "rag/health", "rag/reports/generate", "rag/ingest"):
            assert cap in body["capabilities"]


def test_rag_routes_match_status_capabilities():
    status = client.get("/api/rag/status").json()
    if not status["router_mounted"]:
        # Only the status route exists; everything else must 404.
        for route in ("/api/rag/health", "/api/rag/incidents/search"):
            assert client.get(route).status_code == 404
        return

    # Health
    res = client.get("/api/rag/health")
    assert res.status_code == 200
    health = res.json()
    assert health["status"] == "healthy"
    assert health["retrieval_mode"] in {"dense_chroma", "lexical_fallback"}
    assert isinstance(health["loaded_incidents"], int)

    # Ask
    res = client.post(
        "/api/rag/ask",
        json={"query": "Which incidents were HIGH risk?", "worker_id": 1},
    )
    assert res.status_code == 200
    answer = res.json()
    for key in ("answer", "intent", "retrieval_mode", "citations", "llm_used"):
        assert key in answer
    assert isinstance(answer["answer"], str) and len(answer["answer"]) > 0
    assert isinstance(answer["citations"], list)

    # Structured incident search
    res = client.post(
        "/api/rag/incidents/search", json={"risk_level": "HIGH", "limit": 3}
    )
    assert res.status_code == 200
    search = res.json()
    assert search["count"] >= 1
    for inc in search["incidents"]:
        assert isinstance(inc["frame_id"], int)
        assert inc["risk_level"] == "HIGH"

    # Document search
    res = client.post(
        "/api/rag/documents/search", json={"query": "helmet", "limit": 1}
    )
    assert res.status_code == 200
    assert isinstance(res.json()["documents"], list)

    # Session summary: valid and invalid
    assert client.get("/api/rag/sessions/RE-003/summary").status_code == 200
    invalid = client.get("/api/rag/sessions/1/summary")
    assert invalid.status_code == 404

    # Report generation (JSON) — must not fabricate report history
    res = client.post(
        "/api/rag/reports/generate",
        json={"title": "Contract Test", "risk_level": "HIGH", "format": "json"},
    )
    assert res.status_code == 200
    report = res.json()
    assert report["total_incidents_reported"] >= 1
    assert isinstance(report["incidents"], list)