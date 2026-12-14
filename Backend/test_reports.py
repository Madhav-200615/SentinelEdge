"""Phase B4 report center tests.

Isolation guarantees:
  * Isolated temporary ChromaDB dir is forced before importing the app.
  * The report store and the video job store are redirected to per-test tmp
    paths, so nothing is written into the project tree or the user cache.
  * REPORT_MAX_INCIDENTS is capped small so reports stay fast and tiny.
"""

import io
import json
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault(
    "AI_SENTINEL_CHROMA_DIR", tempfile.mkdtemp(prefix="ai_sentinel_reports_chroma_")
)

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.services import report_service, video_jobs  # noqa: E402

client = TestClient(app)

CSV_HEADER = "frame_id,worker_id,risk_score,risk_level,risk_reasons,hazard_zone_inside,evidence"


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    report_service.store.reports_dir = tmp_path / "reports"
    with video_jobs.store._lock:
        video_jobs.store.jobs_dir = tmp_path / "jobs"
        video_jobs.store._jobs.clear()
        video_jobs.store._cancels.clear()
    monkeypatch.setattr(report_service, "REPORT_MAX_INCIDENTS", 25)
    yield


def post_report(**body):
    return client.post("/api/reports", json=body)


def make_completed_video_job(summary=None):
    params = {"frame_stride": 120, "max_frames": 6, "conf": 0.25}
    job = video_jobs.store.create(
        source={"type": "project", "video_id": "ef-004-fused-demo", "filename": "fused_demo.mp4", "path": "/tmp/x.mp4"},
        params=params,
        enqueue=False,
    )
    jid = job["job_id"]
    result = {
        "job_id": jid,
        "status": "completed",
        "source": job["source"],
        "video": {"width": 1280, "height": 720, "fps": 23.976, "frame_count": 718},
        "summary": summary or {
            "frames_processed": 6, "unique_tracks": 1, "max_risk_score": 80,
            "risk_distribution": {"LOW": 0, "MEDIUM": 0, "HIGH": 0, "CRITICAL": 2},
            "workers": [{"track_id": 1, "max_risk_score": 80, "max_risk_level": "CRITICAL"}],
        },
        "components": {
            "ppe_detection": "available: best.pt",
            "pose_estimation": "unavailable: only offline POSE-001 artifacts exist",
        },
        "risk_model": {"name": "live_ppe_heuristic"},
        "evidence": {"count": 2, "top_frame_file": "top.jpg", "base_url": "x"},
    }
    video_jobs.store.result_path(job["job_id"]).write_text(json.dumps(result), encoding="utf-8")
    video_jobs.store.update(
        job["job_id"], status="completed", result_available=True,
        video=result["video"], components=result["components"], risk_model=result["risk_model"],
    )
    return job["job_id"]


def post_report_json(**body):
    body.setdefault("format", "json")
    return client.post("/api/reports", json=body)


def _no_partial(reports_dir: Path) -> bool:
    if not reports_dir.exists():
        return True
    leftovers = [p.name for p in reports_dir.iterdir() if p.name.startswith(("RPT-", "tmp-"))]
    return not leftovers


# ------------------------------------------------------------------ formatsdef test_json_report_creation_and_content():
    res = client.post("/api/reports", json={"title": "Contract B4", "format": "json", "risk_level": "HIGH"})
    assert res.status_code == 201
    meta = res.json()
    assert meta["report_id"].startswith("RPT-")
    assert meta["format"] == "json"
    assert meta["counts"]["total_incidents"] == sum(meta["counts"]["risk_distribution"].values())
    assert (report_service.store.report_dir(meta["report_id"]) / "metadata.json").exists()

    content = client.get(f"/api/reports/{meta['report_id']}/content")
    assert content.status_code == 200
    body = content.json()
    assert body["report_id"] == meta["report_id"]
    assert body["filters"]["risk_level"] == "HIGH"
    assert all(inc["risk_level"] == "HIGH" for inc in body["incidents"])
    assert body["generated_at"]
    assert "data_source" in body
    assert isinstance(body["limitations"], list)


def test_csv_report_header_and_content():
    res = client.post("/api/reports", json={"format": "csv", "risk_level": "HIGH"})
    assert res.status_code == 201
    rid = res.json()["report_id"]
    dl = client.get(f"/api/reports/{rid}/download")
    assert dl.status_code == 200
    assert dl.headers["content-type"].startswith("text/csv")
    assert "attachment" in dl.headers.get("content-disposition", "")
    text = dl.text
    lines = text.strip().splitlines()
    assert lines[0] == CSV_HEADER
    assert len(lines) >= 1


def test_pdf_generation_signature_and_download():
    res = client.post("/api/reports", json={"format": "pdf"})
    assert res.status_code == 201
    report_id = res.json()["report_id"]
    assert res.json()["file"]["media_type"] == "application/pdf"

    dl = client.get(f"/api/reports/{report_id}/download")
    assert dl.status_code == 200
    assert dl.headers["content-type"] == "application/pdf"
    assert "attachment" in dl.headers["content-disposition"]
    assert dl.content[:5] == b"%PDF-"
    assert len(dl.content) > 500


# ------------------------------------------------------------------- history
def test_history_listing_order_and_filtering():
    ids = []
    for fmt in ("json", "csv", "pdf"):
        res = client.post("/api/reports", json={"format": fmt, "title": f"{fmt} report"})
        assert res.status_code == 201
        ids.append(res.json()["report_id"])
        time.sleep(0.01)

    listing = client.get("/api/reports").json()
    assert listing["count"] >= 3
    listed_ids = [r["report_id"] for r in listing["reports"]]
    assert listed_ids[0] == ids[-1]  # newest first
    created = [r["created_at"] for r in listing["reports"]]
    assert created == sorted(created, reverse=True)

    csv_only = client.get("/api/reports?format=csv").json()
    assert all(r["format"] == "csv" for r in csv_only["reports"])
    assert ids[1] in {r["report_id"] for r in csv_only["reports"]}

    bad = client.get("/api/reports?format=xml")
    assert bad.status_code == 422


def test_metadata_endpoint_and_persistence(tmp_path):
    report_id = client.post("/api/reports", json={"format": "json"}).json()["report_id"]
    meta = client.get(f"/api/reports/{report_id}").json()
    assert meta["report_id"] == report_id
    assert meta["status"] == "completed"
    assert meta["links"]["download"] == f"/api/reports/{report_id}/download"

    # metadata persisted on disk (survives restart)
    on_disk = json.loads((report_service.store.report_dir(report_id) / "metadata.json").read_text())
    assert on_disk["report_id"] == report_id
    assert on_disk["file"]["sha256"]


# -------------------------------------------------------------------- errors
def test_invalid_format_and_risk_level():
    assert client.post("/api/reports", json={"format": "xml"}).status_code == 422
    assert client.post("/api/reports", json={"format": "json", "risk_level": "NOPE"}).status_code == 422
    assert client.post("/api/reports", json={"title": "   "}).status_code == 422


def test_unknown_and_malformed_report_ids():
    assert client.get("/api/reports/RPT-DOESNOTEXIST").status_code == 404
    assert client.get("/api/reports/RPT-zzzzzzzzzzzz").status_code == 404  # lowercase invalid
    assert client.get("/api/reports/not-a-report").status_code == 404
    assert client.get("/api/reports/RPT-000000000000/download").status_code == 404
    assert client.delete("/api/reports/RPT-000000000000").status_code == 404


def test_path_traversal_is_rejected():
    # Encoded and raw traversal attempts must never resolve to a real file.
    for bad in ("..%2f..%2fetc%2fpasswd", "....%2f..%2fmetadata.json", "%2e%2e%2fmetadata.json"):
        res = client.get(f"/api/reports/{bad}/download")
        assert res.status_code in (404, 400, 422)


def test_content_endpoint_json_only():
    csv_id = client.post("/api/reports", json={"format": "csv"}).json()["report_id"]
    pdf_id = client.post("/api/reports", json={"format": "pdf"}).json()["report_id"]
    assert client.get(f"/api/reports/{csv_id}/content").status_code == 409
    assert client.get(f"/api/reports/{pdf_id}/content").status_code == 409


def test_delete_removes_only_that_report():
    keep = client.post("/api/reports", json={"format": "json"}).json()["report_id"]
    drop = client.post("/api/reports", json={"format": "csv"}).json()["report_id"]
    res = client.delete(f"/api/reports/{drop}")
    assert res.status_code == 200 and res.json()["deleted"] is True
    assert client.get(f"/api/reports/{drop}").status_code == 404
    assert not report_service.store.report_dir(drop).exists()
    # the other report and its files are untouched
    assert client.get(f"/api/reports/{keep}").status_code == 200
    assert report_service.store.artifact_path(keep) is not None


# ------------------------------------------------------- video-job association
def test_report_links_completed_video_job():
    job_id = make_completed_video_job()
    res = client.post("/api/reports", json={"format": "json", "video_job_id": job_id})
    assert res.status_code == 201
    meta = res.json()
    assert meta["filters"]["video_job_id"] == job_id
    assert meta["counts"]["video_linked"] is True
    assert meta["video_job"]["job_id"] == job_id
    assert meta["video_job"]["summary"]["frames_processed"] > 0
    # components must be the job's actual reported values, never invented
    assert meta["video_job"]["components"]["pose_estimation"].startswith("unavailable")

    content = client.get(f"/api/reports/{meta['report_id']}/content").json()
    assert content["video_job"]["job_id"] == job_id


def test_report_rejects_unknown_video_job():
    res = client.post("/api/reports", json={"format": "json", "video_job_id": "VID-NOPE"})
    assert res.status_code == 404
    assert "not found" in res.json()["detail"].lower()


def test_report_rejects_incomplete_video_job(tmp_path):
    job = video_jobs.store.create(
        source={"type": "upload", "filename": "x.avi", "path": str(tmp_path / "x.avi")},
        params={"frame_stride": 1, "max_frames": 0, "conf": 0.25},
        enqueue=False,
    )
    res = client.post("/api/reports", json={"format": "json", "video_job_id": job["job_id"]})
    assert res.status_code == 409
    assert "not completed" in res.json()["detail"].lower()


def test_list_filter_by_video_job():
    job_id = make_completed_video_job()
    client.post("/api/reports", json={"format": "json", "video_job_id": job_id})
    client.post("/api/reports", json={"format": "json"})
    listed = client.get(f"/api/reports?video_job_id={job_id}").json()
    assert listed["count"] == 1
    assert listed["reports"][0]["filters"]["video_job_id"] == job_id


# --------------------------------------------------------------- failure paths
def test_renderer_failure_publishes_nothing(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("render exploded")

    monkeypatch.setattr(report_service.report_renderers, "render_json_bytes", boom)
    res = client.post("/api/reports", json={"format": "json"})
    assert res.status_code == 500
    assert _no_partial(report_service.store.reports_dir)


def test_publish_failure_cleans_up_temp(monkeypatch):
    def boom(*a, **k):
        raise OSError("replace failed")

    monkeypatch.setattr(report_service.os, "replace", boom)
    res = client.post("/api/reports", json={"format": "csv"})
    assert res.status_code == 500
    assert _no_partial(report_service.store.reports_dir)


# ------------------------------------------------------------------- placement
def test_reports_stored_outside_project_by_default():
    from app import config

    project_root = Path(str(config.PROJECT_ROOT)).resolve()
    reports_dir = Path(str(config.REPORTS_DIR)).resolve()
    assert project_root not in reports_dir.parents
    assert config.REPORT_FORMATS == ("json", "csv", "pdf")


# ----------------------------------------------------------------- regression
def test_existing_endpoints_intact():
    assert client.get("/api/pipeline/status").status_code == 200
    assert client.get("/api/video/sources").status_code == 200
    assert client.get("/api/rag/status").status_code == 200
    rag_report = client.post(
        "/api/rag/reports/generate",
        json={"title": "Regression", "risk_level": "HIGH", "format": "json"},
    )
    assert rag_report.status_code == 200
    assert rag_report.json()["total_incidents_reported"] >= 1
