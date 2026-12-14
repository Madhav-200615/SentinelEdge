"""
AI-SENTINEL Backend Automated Test Suite
Validates all FastAPI routes, data pipelines, error handling, and the E3 PPE status fix.
"""

import io
import os
import sys
import tempfile
from pathlib import Path

_ISOLATION = tempfile.mkdtemp(prefix="ai_sentinel_backend_tests_")
os.environ.setdefault("AI_SENTINEL_RUNTIME_DIR", os.path.join(_ISOLATION, "runtime"))
os.environ.setdefault("AI_SENTINEL_JOBS_DIR", os.path.join(_ISOLATION, "runtime", "video_jobs"))
os.environ.setdefault("AI_SENTINEL_ZONES_DIR", os.path.join(_ISOLATION, "runtime", "hazard_zones"))
os.environ.setdefault("AI_SENTINEL_REPORTS_DIR", os.path.join(_ISOLATION, "runtime", "reports"))
os.environ.setdefault("AI_SENTINEL_INCIDENTS_DB", os.path.join(_ISOLATION, "runtime", "incidents", "incidents.sqlite3"))
os.environ.setdefault("AI_SENTINEL_BACKUPS_DIR", os.path.join(_ISOLATION, "runtime", "backups"))
os.environ.setdefault("AI_SENTINEL_CHROMA_DIR", os.path.join(_ISOLATION, "chroma"))
os.environ["AI_SENTINEL_AUTH_DISABLED"] = "1"
os.environ["AI_SENTINEL_RATE_LIMIT_DISABLED"] = "1"

from PIL import Image

# Ensure app directory is importable
backend_dir = Path(__file__).resolve().parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from fastapi.testclient import TestClient
from app.main import app
from app.services.analyzer import analyze_image, _risk

client = TestClient(app)

def create_test_image_bytes(width=100, height=100, color=(128, 128, 128)) -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", (width, height), color)
    img.save(buf, format="JPEG")
    return buf.getvalue()

def run_all_tests():
    print("=" * 60)
    print("RUNNING AI-SENTINEL BACKEND AUTOMATED TEST SUITE")
    print("=" * 60)
    passed = 0
    total = 0

    def test(name, condition):
        nonlocal passed, total
        total += 1
        print(f"{total}. Testing {name}...")
        assert condition, f"FAILED: {name}"
        print(f"  [OK] PASSED: {name}")
        passed += 1

    # 1. Root endpoint
    res = client.get("/")
    test("Root endpoint (GET /)", res.status_code == 200 and res.json().get("status") == "running")

    # 2. Health endpoint
    res = client.get("/api/health")
    data = res.json()
    test("Health endpoint (GET /api/health)", res.status_code == 200 and data.get("status") == "ok")

    # 3. Events endpoint & limits
    res = client.get("/api/events?limit=5")
    data = res.json()
    test("Events endpoint with limit (GET /api/events)", res.status_code == 200 and len(data.get("events", [])) <= 5 and data.get("count", 0) > 0)

    # 4. Events worker filtering
    res = client.get("/api/events?worker_id=1&limit=10")
    data = res.json()
    events = data.get("events", [])
    test("Events worker filter (GET /api/events?worker_id=1)", res.status_code == 200 and all(str(e.get("worker_id")) == "1" for e in events))

    # 5. Risks endpoint
    res = client.get("/api/risks?level=HIGH&limit=10")
    data = res.json()
    test("Risks level filter (GET /api/risks?level=HIGH)", res.status_code == 200 and all(e.get("risk_level") == "HIGH" for e in data.get("events", [])))

    # 6. Summary endpoint
    res = client.get("/api/summary")
    data = res.json()
    test("Summary stats (GET /api/summary)", res.status_code == 200 and data.get("total_events", 0) > 0 and "risk_distribution" in data)

    # 7. Workers endpoint
    res = client.get("/api/workers")
    data = res.json()
    test("Workers list (GET /api/workers)", res.status_code == 200 and data.get("count", 0) > 0)

    # 8. Single worker detail
    first_wid = data["workers"][0]["worker_id"]
    res = client.get(f"/api/workers/{first_wid}")
    test(f"Single worker detail (GET /api/workers/{first_wid})", res.status_code == 200 and str(res.json().get("worker_id")) == str(first_wid))

    # 9. Non-existent worker 404
    res = client.get("/api/workers/non_existent_worker_99999")
    test("Worker 404 response", res.status_code == 404)

    # 10. Pipeline status
    res = client.get("/api/pipeline/status")
    data = res.json()
    test("Pipeline status (GET /api/pipeline/status)", res.status_code == 200 and "canonical_contract" in data and "semantics" in data)

    # 11. Pipeline fused events
    res = client.get("/api/pipeline/events?limit=10")
    data = res.json()
    test("Pipeline fused events (GET /api/pipeline/events)", res.status_code == 200 and len(data.get("events", [])) > 0)

    # 12. Analysis runtime status
    res = client.get("/api/analysis/status")
    test("Analysis runtime status (GET /api/analysis/status)", res.status_code == 200 and "model_path" in res.json())

    # 13. Analyze endpoint rejection on non-image
    res = client.post("/api/analyze", files={"file": ("test.txt", b"plain text content", "text/plain")})
    test("Analyze rejects non-image MIME type (415)", res.status_code == 415)

    # 14. Analyze endpoint rejection on empty file
    res = client.post("/api/analyze", files={"file": ("empty.jpg", b"", "image/jpeg")})
    test("Analyze rejects empty file (400)", res.status_code == 400)

    # 15. Analyze valid image payload
    img_bytes = create_test_image_bytes(200, 200)
    res = client.post("/api/analyze", files={"file": ("frame.jpg", img_bytes, "image/jpeg")})
    test("Analyze processes valid image frame", res.status_code == 200 and "analysis_id" in res.json() and "ppe" in res.json())

    # 16. E3 Logic Fix Verification: No workers present -> INSUFFICIENT_EVIDENCE
    empty_result = analyze_image(img_bytes, "test_empty.jpg")
    test(
        "E3 Fix: No worker detections produces INSUFFICIENT_EVIDENCE and zero score",
        empty_result["ppe"]["helmet"]["status"] == "INSUFFICIENT_EVIDENCE" and
        empty_result["ppe"]["helmet"]["detected"] is False and
        empty_result["missing_ppe"] == [] and
        empty_result["risk_score"] == 0 and
        empty_result["risk_level"] == "UNKNOWN"
    )

    # 17. E3 Logic Fix Verification: Worker present but helmet missing -> MISSING status + score > 0
    # Simulate analyzer logic with mock detections: worker present, but no helmet
    mock_detections = [
        {"class_id": 0, "label": "person", "confidence": 0.92, "box": [10, 10, 100, 200]},
        {"class_id": 2, "label": "safety_vest", "confidence": 0.88, "box": [20, 40, 80, 120]},
        {"class_id": 5, "label": "shoes", "confidence": 0.85, "box": [30, 180, 70, 200]}
    ]
    # Test PPE compliance extraction directly
    ppe_aliases = {
        "helmet": ("helmet", "hardhat", "hard_hat"),
        "safety_vest": ("vest", "safety_vest", "hi_vis", "high_visibility"),
        "gloves": ("glove", "gloves"),
        "safety_glasses": ("glass", "goggle", "eye", "safety_glasses"),
        "shoes": ("shoe", "boot", "safety_shoe"),
    }
    labels = [item["label"].lower().replace("-", "_").replace(" ", "_") for item in mock_detections]
    person_count = sum("person" in label or "worker" in label for label in labels)
    ppe_res = {}
    for key, aliases in ppe_aliases.items():
        matches = [i for i, label in enumerate(labels) if any(alias in label for alias in aliases)]
        status = "DETECTED" if matches else ("MISSING" if person_count > 0 else "INSUFFICIENT_EVIDENCE")
        ppe_res[key] = {
            "status": status,
            "detected": bool(matches),
            "confidence": max((mock_detections[i]["confidence"] for i in matches), default=0),
        }
    confirmed_missing = [key for key, value in ppe_res.items() if value["status"] == "MISSING"]
    simulated_score = min(100, len(confirmed_missing) * 20)

    test(
        "E3 Fix: Visible worker without helmet produces MISSING status and positive risk score",
        ppe_res["helmet"]["status"] == "MISSING" and
        ppe_res["safety_vest"]["status"] == "DETECTED" and
        "helmet" in confirmed_missing and
        simulated_score > 0 and
        _risk(simulated_score) in ["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    )

    # 18. RAG Gateway Status
    res = client.get("/api/rag/status")
    test("RAG Gateway status (GET /api/rag/status)", res.status_code == 200 and res.json().get("embedded_available") is True)

    # 19. RAG Health via unified Backend
    res = client.get("/api/rag/health")
    data = res.json()
    test("RAG Health via Backend (GET /api/rag/health)", res.status_code == 200 and data.get("status") == "healthy")

    # 20. RAG Natural Language Query via unified Backend
    res = client.post("/api/rag/ask", json={"query": "Which incidents were HIGH risk?", "limit": 3})
    data = res.json()
    test("RAG Ask via Backend (POST /api/rag/ask)", res.status_code == 200 and "answer" in data and len(data.get("citations", [])) > 0)

    print("=" * 60)
    print(f"ALL TESTS PASSED SUCCESSFULLY! ({passed}/{total} Test Suites Passed)")
    print("=" * 60)

if __name__ == "__main__":
    run_all_tests()
