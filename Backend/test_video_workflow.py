"""Phase B3 recorded-video workflow tests.

Isolation guarantees:
  * An isolated temporary ChromaDB dir is forced before importing the app.
  * The video job store and upload temp dir are redirected to a per-test tmp
    path, so nothing is written into the project tree or the user cache.
  * Inference is mocked via ``video_processor.get_runner`` so tests are fast
    and deterministic and never load the real YOLO model.

A separate opt-in real-video smoke test (``test_real_project_video_smoke``)
runs only when ``AI_SENTINEL_RUN_VIDEO_SMOKE=1``.
"""

import io
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

os.environ.setdefault(
    "AI_SENTINEL_CHROMA_DIR", tempfile.mkdtemp(prefix="ai_sentinel_video_chroma_")
)

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import numpy as np  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.routes import video as video_routes  # noqa: E402
from app.services import hazard_zones, video_jobs, video_processor  # noqa: E402

client = TestClient(app)

PPE_ITEMS = ["helmet", "safety_vest", "gloves", "safety_glasses", "shoes"]
TERMINAL = {"completed", "failed", "cancelled", "interrupted"}


def make_avi(path: Path, frames: int = 8, size=(64, 48)) -> Path:
    import cv2

    fourcc = cv2.VideoWriter_fourcc(*"MJPG")
    writer = cv2.VideoWriter(str(path), fourcc, 10.0, size)
    assert writer.isOpened(), "Test environment cannot open a MJPG VideoWriter."
    for i in range(frames):
        writer.write(np.full((size[1], size[0], 3), (i * 20) % 255, dtype=np.uint8))
    writer.release()
    return path


class FakeRunner:
    def __init__(self, conf=0.25):
        self.conf = conf
        self.calls = 0

    def process_frame(self, frame):
        self.calls += 1
        annotated = frame.copy() if frame is not None else None
        ppe = {
            item: {"status": "DETECTED", "detected": True}
            for item in PPE_ITEMS
        }
        ppe["helmet"] = {"status": "MISSING", "detected": False}
        evaluations = [{
            "track_id": 1,
            "risk_score": 40,
            "risk_level": "MEDIUM",
            "ppe": ppe,
        }]
        return annotated, evaluations


class FailRunner:
    def process_frame(self, frame):
        raise RuntimeError("synthetic inference failure")


class BlockingRunner:
    def __init__(self, gate: threading.Event):
        self.gate = gate

    def process_frame(self, frame):
        self.gate.wait(timeout=5)
        return frame, [{
            "track_id": 7,
            "risk_score": 20,
            "risk_level": "MEDIUM",
            "ppe": {item: {"status": "DETECTED", "detected": True} for item in PPE_ITEMS},
        }]


@pytest.fixture(autouse=True)
def isolated_store(tmp_path, monkeypatch):
    with video_jobs.store._lock:
        video_jobs.store.jobs_dir = tmp_path
        video_jobs.store._jobs.clear()
        video_jobs.store._cancels.clear()
    monkeypatch.setattr(video_routes, "JOBS_DIR", tmp_path)
    monkeypatch.setattr(hazard_zones.store, "zones_dir", tmp_path / "zones")
    monkeypatch.setattr(video_processor, "get_runner", lambda conf=0.25: FakeRunner(conf))
    yield


def wait_terminal(job_id: str, timeout: float = 15.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        job = client.get(f"/api/video/jobs/{job_id}").json()
        if job["status"] in TERMINAL:
            return job
        time.sleep(0.05)
    raise AssertionError(f"Job {job_id} did not finish within {timeout}s")


def upload_avi(avi: Path, **form):
    data = avi.read_bytes()
    return client.post(
        "/api/video/jobs",
        files={"file": (avi.name, io.BytesIO(data), "video/x-msvideo")},
        data=form or {},
    )


# --------------------------------------------------------------------- sources
def test_video_sources_lists_allowlist():
    res = client.get("/api/video/sources")
    assert res.status_code == 200
    body = res.json()
    ids = {v["video_id"] for v in body["videos"]}
    assert "ef-004-fused-demo" in ids
    assert body["max_upload_mb"] > 0
    assert ".mp4" in body["allowed_extensions"]


# ------------------------------------------------------------------ validation
def test_upload_rejects_unsupported_extension():
    res = client.post(
        "/api/video/jobs",
        files={"file": ("clip.txt", io.BytesIO(b"not a video"), "text/plain")},
    )
    assert res.status_code == 415


def test_upload_rejects_empty_file():
    res = client.post(
        "/api/video/jobs",
        files={"file": ("clip.avi", io.BytesIO(b""), "video/x-msvideo")},
    )
    assert res.status_code == 400


def test_upload_rejects_oversize_file(tmp_path, monkeypatch):
    monkeypatch.setattr(video_routes, "MAX_VIDEO_MB", 0)
    avi = make_avi(tmp_path / "big.avi")
    res = upload_avi(avi)
    assert res.status_code == 413


def test_upload_rejects_bad_params(tmp_path):
    avi = make_avi(tmp_path / "p.avi")
    res = upload_avi(avi, frame_stride=0)
    assert res.status_code == 422


def test_from_project_unknown_id():
    res = client.post("/api/video/jobs/from-project", json={"video_id": "does-not-exist"})
    assert res.status_code == 404


# ------------------------------------------------------------------- lifecycle
def test_upload_lifecycle_and_result(tmp_path):
    avi = make_avi(tmp_path / "clip.avi", frames=8)
    res = upload_avi(avi)
    assert res.status_code == 202
    job_id = res.json()["job_id"]

    job = wait_terminal(job_id)
    assert job["status"] == "completed"
    assert job["result_available"] is True
    assert job["progress"]["frames_processed"] == 8
    assert job["video"]["frame_count"] == 8

    result = client.get(f"/api/video/jobs/{job_id}/result")
    assert result.status_code == 200
    body = result.json()
    assert body["summary"]["unique_tracks"] == 1
    assert body["summary"]["max_risk_score"] == 40
    assert body["summary"]["risk_distribution"]["MEDIUM"] == 8
    assert body["evidence"]["count"] > 0
    assert body["components"]["pose_estimation"].startswith("unavailable")
    assert body["risk_model"]["name"] == "live_ppe_heuristic"

    listing = client.get("/api/video/jobs").json()
    assert any(j["job_id"] == job_id for j in listing["jobs"])


def test_result_available_only_when_completed(tmp_path):
    params = {"frame_stride": 1, "max_frames": 0, "conf": 0.25}
    job = video_jobs.store.create(
        source={"type": "upload", "filename": "x.avi", "path": str(tmp_path / "x.avi")},
        params=params,
        enqueue=False,
    )
    res = client.get(f"/api/video/jobs/{job['job_id']}/result")
    assert res.status_code == 409


def test_frame_sampling_reduces_work(tmp_path):
    avi = make_avi(tmp_path / "sample.avi", frames=10)
    res = upload_avi(avi, frame_stride=3)
    job_id = res.json()["job_id"]
    job = wait_terminal(job_id)
    assert job["status"] == "completed"
    # frames 0,3,6,9 -> 4 processed frames
    assert job["progress"]["frames_processed"] == 4


# ------------------------------------------------------------------- evidence
def test_evidence_retrieval_and_validation(tmp_path):
    avi = make_avi(tmp_path / "ev.avi")
    job_id = upload_avi(avi).json()["job_id"]
    wait_terminal(job_id)

    files = list(video_jobs.store.evidence_dir(job_id).glob("*.jpg"))
    assert files
    name = files[0].name
    res = client.get(f"/api/video/jobs/{job_id}/evidence/{name}")
    assert res.status_code == 200
    assert res.headers["content-type"] == "image/jpeg"

    bad = client.get(f"/api/video/jobs/{job_id}/evidence/notanimage.txt")
    assert res.status_code == 200 and bad.status_code == 400


# ---------------------------------------------------------------- failure path
def test_inference_failure_is_reported(tmp_path, monkeypatch):
    monkeypatch.setattr(video_processor, "get_runner", lambda conf=0.25: FailRunner())
    avi = make_avi(tmp_path / "fail.avi", frames=4)
    job_id = upload_avi(avi).json()["job_id"]
    job = wait_terminal(job_id)
    assert job["status"] == "failed"
    assert job["error"]["error"] == "INFERENCE_FAILED"

    res = client.get(f"/api/video/jobs/{job_id}/result")
    assert res.status_code == 409


# ---------------------------------------------------------------- cancellation
def test_cancel_queued_job(tmp_path):
    params = {"frame_stride": 1, "max_frames": 0, "conf": 0.25}
    job = video_jobs.store.create(
        source={"type": "upload", "filename": "q.avi", "path": str(tmp_path / "q.avi")},
        params=params,
        enqueue=False,
    )
    res = client.post(f"/api/video/jobs/{job['job_id']}/cancel")
    assert res.status_code == 200
    assert res.json()["status"] == "cancelled"


def test_cancel_running_job(tmp_path, monkeypatch):
    gate = threading.Event()
    monkeypatch.setattr(video_processor, "get_runner", lambda conf=0.25: BlockingRunner(gate))
    avi = make_avi(tmp_path / "block.avi", frames=20)
    job_id = upload_avi(avi).json()["job_id"]

    deadline = time.time() + 5
    while time.time() < deadline:
        if client.get(f"/api/video/jobs/{job_id}").json()["status"] == "running":
            break
        time.sleep(0.02)

    assert client.post(f"/api/video/jobs/{job_id}/cancel").status_code == 200
    gate.set()
    job = wait_terminal(job_id)
    assert job["status"] == "cancelled"


def test_missing_job_404():
    assert client.get("/api/video/jobs/NOPE").status_code == 404
    assert client.get("/api/video/jobs/NOPE/result").status_code == 404
    assert client.post("/api/video/jobs/NOPE/cancel").status_code == 404


# ---------------------------------------------------- existing endpoints intact
def test_existing_endpoints_still_work(tmp_path):
    assert client.get("/api/pipeline/status").status_code == 200
    assert client.get("/api/events?limit=1").status_code == 200
    assert client.get("/api/workers").status_code == 200
    assert client.get("/api/rag/status").status_code == 200
    assert client.get("/api/analysis/status").status_code == 200


# ------------------------------------------------------------ annotated output
def test_annotated_video_artifact_and_range(tmp_path):
    avi = make_avi(tmp_path / "annotated.avi", frames=8)
    job_id = upload_avi(avi).json()["job_id"]
    job = wait_terminal(job_id)
    assert job["status"] == "completed"
    annotated = job["annotated_video"]
    assert annotated["available"] is True
    assert annotated["codec"] in {"avc1", "mp4v"}
    assert annotated["frames_written"] == 8
    assert job["annotated_url"] == f"/api/video/jobs/{job_id}/annotated"

    result = client.get(f"/api/video/jobs/{job_id}/result").json()
    assert result["annotated"]["available"] is True
    assert result["summary"]["ppe_summary"]

    full = client.get(f"/api/video/jobs/{job_id}/annotated")
    assert full.status_code == 200
    assert full.headers["content-type"] == "video/mp4"
    assert full.headers["accept-ranges"] == "bytes"
    assert len(full.content) == annotated["size_bytes"]

    partial = client.get(
        f"/api/video/jobs/{job_id}/annotated",
        headers={"Range": "bytes=0-99"},
    )
    assert partial.status_code == 206
    assert partial.headers["content-range"] == f"bytes 0-99/{annotated['size_bytes']}"
    assert partial.content == full.content[:100]


def test_annotated_video_missing_returns_404(tmp_path):
    params = {"frame_stride": 1, "max_frames": 0, "conf": 0.25}
    job = video_jobs.store.create(
        source={"type": "upload", "filename": "x.avi", "path": str(tmp_path / "x.avi")},
        params=params,
        enqueue=False,
    )
    res = client.get(f"/api/video/jobs/{job['job_id']}/annotated")
    assert res.status_code == 404


# --------------------------------------------------------- real video smoke (opt-in)
@pytest.mark.skipif(
    os.getenv("AI_SENTINEL_RUN_VIDEO_SMOKE") != "1",
    reason="set AI_SENTINEL_RUN_VIDEO_SMOKE=1 to run real-model video inference",
)
def test_real_project_video_smoke():
    from app.config import PROJECT_VIDEOS

    path = PROJECT_VIDEOS["ef-004-fused-demo"]
    if not path.exists():
        pytest.skip("project smoke video missing")

    import importlib

    importlib.reload(video_processor)
    res = client.post(
        "/api/video/jobs/from-project",
        json={"video_id": "ef-004-fused-demo", "frame_stride": 120, "max_frames": 6},
    )
    assert res.status_code == 202
    job = wait_terminal(res.json()["job_id"], timeout=600)
    assert job["status"] == "completed"
    result = client.get(f"/api/video/jobs/{job['job_id']}/result").json()
    assert result["summary"]["frames_processed"] > 0
    annotated = job["annotated_video"]
    assert annotated["available"] is True
    assert annotated["codec"] in {"avc1", "mp4v"}
    assert annotated["frames_written"] > 0
    assert job["annotated_url"] == f"/api/video/jobs/{job['job_id']}/annotated"
    probe = client.get(
        f"/api/video/jobs/{job['job_id']}/annotated",
        headers={"Range": "bytes=0-63"},
    )
    assert probe.status_code == 206
    assert len(probe.content) == 64
