"""Phase B7 API hardening tests.

Covers the original-video media endpoint (full + byte-range responses), upload
validation/cleanup, CORS allowlisting, error envelopes, pagination, and the
guarantee that server filesystem paths are not exposed by video/report APIs.
"""

import io
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault(
    "AI_SENTINEL_CHROMA_DIR", tempfile.mkdtemp(prefix="ai_sentinel_b7_chroma_")
)

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import numpy as np  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.config import parse_cors_origins  # noqa: E402
from app.main import app  # noqa: E402
from app.routes import video as video_routes  # noqa: E402
from app.services import data_service, hazard_zones, report_service, video_jobs  # noqa: E402

client = TestClient(app)


def make_avi(path: Path, frames: int = 4, size=(64, 48)) -> Path:
    import cv2

    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10.0, size)
    assert writer.isOpened(), "Test environment cannot open a MJPG VideoWriter."
    for i in range(frames):
        writer.write(np.full((size[1], size[0], 3), (i * 30) % 255, dtype=np.uint8))
    writer.release()
    return path


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    jobs = tmp_path / "jobs"
    with video_jobs.store._lock:
        video_jobs.store.jobs_dir = jobs
        video_jobs.store._jobs.clear()
        video_jobs.store._cancels.clear()
    monkeypatch.setattr(video_routes, "JOBS_DIR", jobs)
    monkeypatch.setattr(hazard_zones.store, "zones_dir", tmp_path / "zones")
    # Keep uploads queued: B7 tests exercise transport/storage, not inference.
    monkeypatch.setattr(video_jobs.store, "enqueue", lambda job_id: None)
    report_service.store.reports_dir = tmp_path / "reports"
    monkeypatch.setattr(report_service, "REPORT_MAX_INCIDENTS", 5)
    yield


def upload(path: Path, filename: str | None = None, mime: str = "video/x-msvideo"):
    return client.post(
        "/api/video/jobs",
        files={"file": (filename or path.name, io.BytesIO(path.read_bytes()), mime)},
    )


def leftovers() -> list[Path]:
    jobs_dir = Path(video_routes.JOBS_DIR)
    return list(jobs_dir.glob("_upload_*")) if jobs_dir.exists() else []


def completed_job_with_source(source: dict) -> str:
    job = video_jobs.store.create(
        source=source,
        params={"frame_stride": 1, "max_frames": 0, "conf": 0.25},
        enqueue=False,
    )
    jid = job["job_id"]
    result = {
        "job_id": jid,
        "status": "completed",
        "source": job["source"],
        "summary": {"frames_processed": 1},
        "components": {},
        "risk_model": {"name": "live_ppe_heuristic"},
        "evidence": {"count": 0},
    }
    video_jobs.store.result_path(jid).write_text(__import__("json").dumps(result), encoding="utf-8")
    video_jobs.store.update(jid, status="completed", result_available=True)
    return jid


# ----------------------------------------------------------------- media
def test_media_full_and_range_responses(tmp_path):
    avi = make_avi(tmp_path / "clip.avi")
    body = avi.read_bytes()
    res = upload(avi)
    assert res.status_code == 202
    jid = res.json()["job_id"]

    full = client.get(f"/api/video/jobs/{jid}/media")
    assert full.status_code == 200
    assert full.headers["content-type"] == "video/x-msvideo"
    assert full.headers["accept-ranges"] == "bytes"
    assert full.content == body

    first = client.get(f"/api/video/jobs/{jid}/media", headers={"Range": "bytes=0-99"})
    assert first.status_code == 206
    assert first.headers["content-range"] == f"bytes 0-99/{len(body)}"
    assert first.content == body[:100]

    last = client.get(f"/api/video/jobs/{jid}/media", headers={"Range": "bytes=-100"})
    assert last.status_code == 206
    assert last.content == body[-100:]

    bad = client.get(f"/api/video/jobs/{jid}/media", headers={"Range": "bytes=999999999-"})
    assert bad.status_code == 416

    head = client.head(f"/api/video/jobs/{jid}/media")
    assert head.status_code == 200
    assert head.headers["content-length"] == str(len(body))
    assert head.content == b""


def test_media_rejects_tampered_or_missing_sources(tmp_path):
    outside = completed_job_with_source({
        "type": "upload", "filename": "x.avi", "path": "/etc/passwd",
    })
    assert client.get(f"/api/video/jobs/{outside}/media").status_code == 404

    project = completed_job_with_source({
        "type": "project", "video_id": "ef-004-fused-demo",
        "filename": "fused_demo.mp4", "path": "/etc/passwd",
    })
    assert client.get(f"/api/video/jobs/{project}/media").status_code == 404

    missing = completed_job_with_source({
        "type": "upload", "filename": "x.avi",
        "path": str(Path(video_routes.JOBS_DIR) / "nope" / "source.avi"),
    })
    assert client.get(f"/api/video/jobs/{missing}/media").status_code == 404

    symlink_job = video_jobs.store.create(
        source={"type": "upload", "filename": "x.avi",
                "path": str(video_jobs.store.job_dir("VID-SYMLINK") / "source.avi")},
        params={"frame_stride": 1, "max_frames": 0, "conf": 0.25},
        enqueue=False,
    )
    link = video_jobs.store.job_dir(symlink_job["job_id"]) / "source.avi"
    link.symlink_to("/etc/passwd")
    assert client.get(f"/api/video/jobs/{symlink_job['job_id']}/media").status_code == 404

    assert client.get("/api/video/jobs/NOPE/media").status_code == 404


def test_stream_alias_is_available(tmp_path):
    avi = make_avi(tmp_path / "alias.avi")
    jid = upload(avi).json()["job_id"]
    assert client.get(f"/api/video/jobs/{jid}/stream").status_code == 200


# ---------------------------------------------------------------- uploads
def test_upload_requires_decodable_content_and_valid_mime(tmp_path):
    bad_content = client.post(
        "/api/video/jobs",
        files={"file": ("fake.mp4", io.BytesIO(b"not a video"), "video/mp4")},
    )
    assert bad_content.status_code == 415
    assert not leftovers()

    avi = make_avi(tmp_path / "real.avi")
    bad_mime = upload(avi, mime="text/plain")
    assert bad_mime.status_code == 415
    assert not leftovers()
    assert client.get("/api/video/jobs").json()["count"] == 0


def test_upload_rejects_directory_filename(tmp_path):
    avi = make_avi(tmp_path / "path.avi")
    for name in ("../../evil.avi", "..\\evil.avi"):
        res = upload(avi, filename=name)
        assert res.status_code == 400
    assert not leftovers()
    assert not (Path(video_routes.JOBS_DIR).parent / "evil.avi").exists()


def test_upload_temp_names_are_unique(tmp_path):
    a = video_routes._new_upload_temp(".avi")
    b = video_routes._new_upload_temp(".avi")
    try:
        assert a != b
        assert a.exists() and b.exists()
        assert a.name.startswith("_upload_") and b.name.startswith("_upload_")
    finally:
        a.unlink(missing_ok=True)
        b.unlink(missing_ok=True)


def test_same_filename_uploads_do_not_collide(tmp_path):
    avi = make_avi(tmp_path / "same.avi")
    first = upload(avi)
    second = upload(avi)
    assert first.status_code == 202 and second.status_code == 202
    assert first.json()["job_id"] != second.json()["job_id"]
    assert first.json()["source"]["filename"] == "same.avi"
    assert second.json()["source"]["filename"] == "same.avi"
    assert not leftovers()

    for jid in (first.json()["job_id"], second.json()["job_id"]):
        source = Path(video_jobs.store.job_dir(jid) / "source.avi")
        assert source.exists()
    assert client.get("/api/video/jobs").json()["count"] == 2


def test_upload_cleanup_on_move_failure(tmp_path, monkeypatch):
    def boom(*args, **kwargs):
        raise OSError("move failed")

    monkeypatch.setattr(video_routes.shutil, "move", boom)
    no_raise = TestClient(app, raise_server_exceptions=False)
    avi = make_avi(tmp_path / "move.avi")
    res = no_raise.post(
        "/api/video/jobs",
        files={"file": ("move.avi", io.BytesIO(avi.read_bytes()), "video/x-msvideo")},
    )
    assert res.status_code == 500
    assert not leftovers()
    assert client.get("/api/video/jobs").json()["count"] == 0


# ------------------------------------------------------------------ CORS
def test_cors_allows_only_explicit_origins():
    allowed = "http://localhost:5173"
    res = client.get("/api/health", headers={"Origin": allowed})
    assert res.headers["access-control-allow-origin"] == allowed
    assert res.headers["access-control-allow-credentials"] == "true"

    evil = client.get("/api/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in evil.headers

    preflight = client.options(
        "/api/health",
        headers={"Origin": allowed, "Access-Control-Request-Method": "GET"},
    )
    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == allowed


def test_cors_configuration_rejects_wildcard():
    assert parse_cors_origins("https://a.example, https://b.example/") == (
        "https://a.example", "https://b.example",
    )
    with pytest.raises(RuntimeError):
        parse_cors_origins("*")


# --------------------------------------------------------------- contracts
def test_error_envelopes_preserve_detail_and_add_code():
    missing = client.get("/api/video/jobs/NOPE")
    assert missing.status_code == 404
    assert isinstance(missing.json()["detail"], str)
    assert missing.json()["error"]["code"] == "NOT_FOUND"

    invalid = client.get("/api/events?limit=-1")
    assert invalid.status_code == 422
    assert isinstance(invalid.json()["detail"], list)
    assert invalid.json()["error"]["code"] == "VALIDATION_ERROR"


def test_missing_canonical_data_returns_503_without_path(tmp_path, monkeypatch):
    missing = tmp_path / "missing-risk-events.json"
    monkeypatch.setattr(data_service, "RISK_EVENTS_FILE", missing)
    res = client.get("/api/events")
    assert res.status_code == 503
    assert res.json()["error"]["code"] == "DATA_UNAVAILABLE"
    assert str(missing) not in res.text
    assert str(tmp_path) not in res.text


def test_video_responses_do_not_expose_server_paths(tmp_path):
    avi = make_avi(tmp_path / "safe.avi")
    created = upload(avi).json()
    jid = created["job_id"]
    assert "path" not in created["source"]
    assert created["media_url"] == f"/api/video/jobs/{jid}/media"
    assert str(tmp_path) not in str(created)

    job = client.get(f"/api/video/jobs/{jid}").json()
    assert "path" not in job["source"]
    assert str(tmp_path) not in str(job)

    listing = client.get("/api/video/jobs").json()
    assert all("path" not in item["source"] for item in listing["jobs"])
    assert str(tmp_path) not in str(listing)

    sources = client.get("/api/video/sources").json()
    assert all("path" not in item for item in sources["videos"])
    assert str(tmp_path) not in str(sources)


def test_result_and_report_video_sources_do_not_expose_paths(tmp_path):
    source_path = tmp_path / "internal-source.avi"
    source_path.write_bytes(b"x")
    jid = completed_job_with_source({
        "type": "upload", "filename": "internal-source.avi", "path": str(source_path),
    })

    result = client.get(f"/api/video/jobs/{jid}/result")
    assert result.status_code == 200
    assert "path" not in result.json()["source"]
    assert str(tmp_path) not in result.text

    created = client.post("/api/reports", json={"format": "json", "video_job_id": jid})
    assert created.status_code == 201
    meta = created.json()
    assert "path" not in meta["video_job"]["source"]
    assert str(tmp_path) not in str(meta)

    content = client.get(f"/api/reports/{meta['report_id']}/content")
    assert content.status_code == 200
    assert "path" not in content.json()["video_job"]["source"]
    assert str(tmp_path) not in content.text

    fetched = client.get(f"/api/reports/{meta['report_id']}").json()
    assert "path" not in fetched["video_job"]["source"]
    listed = client.get("/api/reports").json()
    assert all("path" not in item.get("video_job", {}).get("source", {})
               for item in listed["reports"] if item.get("video_job"))


# -------------------------------------------------------------- pagination
def test_report_history_pagination_is_additive():
    for i in range(3):
        res = client.post("/api/reports", json={"format": "json", "title": f"B7 {i}"})
        assert res.status_code == 201

    first = client.get("/api/reports?limit=2").json()
    assert first["count"] == 2
    assert first["total"] == 3
    assert first["limit"] == 2
    assert first["offset"] == 0
    assert first["has_more"] is True
    assert len(first["reports"]) == 2

    second = client.get("/api/reports?limit=2&offset=2").json()
    assert second["count"] == 1
    assert second["total"] == 3
    assert second["offset"] == 2
    assert second["has_more"] is False


def test_health_contract_remains_typed_and_intact():
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert isinstance(body["risk_events_file_exists"], bool)
    assert isinstance(body["risk_summary_file_exists"], bool)
