"""Phase B8 hazard-zone configuration and intrusion tests.

All configuration and video jobs are redirected to per-test temporary
directories. Inference is mocked, so these tests never load YOLO and never
write into the project tree or the user cache.
"""

import io
import json
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault(
    "AI_SENTINEL_CHROMA_DIR", tempfile.mkdtemp(prefix="ai_sentinel_b8_chroma_")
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
from app.services.hazard_zones import (  # noqa: E402
    HazardZoneStore,
    ZoneConfigError,
    bottom_center_reference,
    point_in_polygon,
)

client = TestClient(app)
PPE_ITEMS = ["helmet", "safety_vest", "gloves", "safety_glasses", "shoes"]
TERMINAL = {"completed", "failed", "cancelled", "interrupted"}
PROJECT_ID = "ef-004-fused-demo"
INSIDE_BBOX = [8.0, 10.0, 24.0, 40.0]
OUTSIDE_BBOX = [48.0, 10.0, 60.0, 40.0]
ZONE_POLYGON = [[0.1, 0.7], [0.6, 0.7], [0.6, 0.95], [0.1, 0.95]]


def make_avi(path: Path, frames: int = 8, size=(64, 48)) -> Path:
    import cv2

    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10.0, size)
    assert writer.isOpened(), "Test environment cannot open a MJPG VideoWriter."
    for index in range(frames):
        writer.write(np.full((size[1], size[0], 3), (index * 20) % 255, dtype=np.uint8))
    writer.release()
    return path


def evaluation(bbox, track_id=1, score=20):
    return {
        "track_id": track_id,
        "bbox": bbox,
        "risk_score": score,
        "risk_level": "MEDIUM",
        "ppe": {item: {"status": "DETECTED", "detected": True} for item in PPE_ITEMS},
    }


class SequenceRunner:
    def __init__(self, frames):
        self.frames = frames
        self.calls = 0
        self.conf = 0.25

    def process_frame(self, frame):
        index = min(self.calls, len(self.frames) - 1)
        self.calls += 1
        specs = self.frames[index]
        evaluations = [evaluation(bbox, track_id) for track_id, bbox in specs]
        return frame.copy(), evaluations


class StaticRunner(SequenceRunner):
    def __init__(self, bbox=INSIDE_BBOX, track_id=1):
        super().__init__([[(track_id, bbox)]])


class NoBBoxRunner:
    def process_frame(self, frame):
        return frame, [{"track_id": 1, "risk_score": 20, "risk_level": "MEDIUM", "ppe": {}}]


class EmptyRunner:
    def process_frame(self, frame):
        return frame, []


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    jobs = tmp_path / "jobs"
    with video_jobs.store._lock:
        video_jobs.store.jobs_dir = jobs
        video_jobs.store._jobs.clear()
        video_jobs.store._cancels.clear()
    monkeypatch.setattr(video_routes, "JOBS_DIR", jobs)
    monkeypatch.setattr(hazard_zones.store, "zones_dir", tmp_path / "zones")
    monkeypatch.setattr(video_processor, "get_runner", lambda conf=0.25: StaticRunner())
    yield


def wait_terminal(job_id: str, timeout: float = 15.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        job = client.get(f"/api/video/jobs/{job_id}").json()
        if job["status"] in TERMINAL:
            return job
        time.sleep(0.05)
    raise AssertionError(f"Job {job_id} did not finish within {timeout}s")


def make_job(tmp_path, *, source=None, video_id=PROJECT_ID, frames=8, enqueue=False):
    avi = make_avi(tmp_path / f"{video_id}-{time.time_ns()}.avi", frames=frames)
    job = video_jobs.store.create(
        source=source or {
            "type": "project", "video_id": video_id, "filename": avi.name, "path": str(avi),
        },
        params={"frame_stride": 1, "max_frames": 0, "conf": 0.25},
        enqueue=enqueue,
    )
    return job, avi


def run_job(job, runner, monkeypatch):
    monkeypatch.setattr(video_processor, "get_runner", lambda conf=0.25: runner)
    video_jobs.store.enqueue(job["job_id"])
    return wait_terminal(job["job_id"])


def zone_payload(name="Danger", polygon=None, enabled=True):
    return {
        "name": name,
        "polygon": polygon or ZONE_POLYGON,
        "enabled": enabled,
    }


def create_zone(owner_type="job", owner_id="VID-TEST", **overrides):
    payload = zone_payload(**overrides)
    return hazard_zones.store.create(owner_type, owner_id, payload)


# ----------------------------------------------------------------- geometry
def test_point_in_polygon_and_bottom_center_reference():
    square = [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]]
    assert point_in_polygon([0.5, 0.5], square)
    assert point_in_polygon([0.1, 0.5], square)
    assert not point_in_polygon([0.95, 0.5], square)
    normalized, pixel = bottom_center_reference([10, 20, 30, 40], 100, 50)
    assert normalized == [0.2, 0.8]
    assert pixel == [20.0, 40.0]


# ------------------------------------------------------------ store validation
def test_zone_store_persists_stable_ids_atomically(tmp_path):
    store = HazardZoneStore(tmp_path / "zones")
    created = store.create("project", PROJECT_ID, zone_payload())
    assert created["zone_id"].startswith("HZ-")
    assert (tmp_path / "zones" / "project" / PROJECT_ID / "zones.json").exists()

    reloaded = HazardZoneStore(tmp_path / "zones")
    stored = reloaded.get_zone("project", PROJECT_ID, created["zone_id"])
    assert stored["name"] == "Danger"
    assert stored["polygon"] == ZONE_POLYGON

    updated = reloaded.update(
        "project", PROJECT_ID, created["zone_id"],
        zone_payload(name="Updated", enabled=False),
    )
    assert updated["zone_id"] == created["zone_id"]
    assert updated["created_at"] == created["created_at"]
    assert reloaded.list_zones("project", PROJECT_ID, enabled_only=True) == []


def test_corrupt_zone_config_returns_explicit_error():
    path = hazard_zones.store.config_path("project", PROJECT_ID)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({
        "version": 1,
        "owner_type": "project",
        "owner_id": PROJECT_ID,
        "coordinate_system": "normalized",
        "zones": [{"name": "Broken", "polygon": ZONE_POLYGON}],
    }), encoding="utf-8")

    response = client.get(f"/api/video/zones/project/{PROJECT_ID}")
    assert response.status_code == 500
    assert "invalid id" in response.json()["detail"]


def test_zone_store_rejects_invalid_polygons_and_duplicate_names():
    store = HazardZoneStore(Path(tempfile.mkdtemp()) / "zones")
    invalid = [
        zone_payload(polygon=[[0.1, 0.1], [0.2, 0.2]]),
        zone_payload(polygon=[[0.1, 0.1], [1.1, 0.2], [0.3, 0.3]]),
        zone_payload(polygon=[[0.1, 0.1], [0.9, 0.9], [0.1, 0.9], [0.9, 0.1]]),
        zone_payload(polygon=[[0.1, 0.1], [0.1, 0.1], [0.2, 0.2]]),
    ]
    for payload in invalid:
        with pytest.raises(ZoneConfigError) as exc:
            store.create("project", PROJECT_ID, payload)
        assert exc.value.status_code == 422

    store.create("project", PROJECT_ID, zone_payload())
    with pytest.raises(ZoneConfigError) as exc:
        store.create("project", PROJECT_ID, zone_payload(name="danger"))
    assert exc.value.status_code == 409


def test_zone_owner_isolation_and_traversal_rejected():
    store = HazardZoneStore(Path(tempfile.mkdtemp()) / "zones")
    store.create("project", PROJECT_ID, zone_payload(name="Project zone"))
    store.create("job", "VID-AAAAAAAAAAAA", zone_payload(name="Job zone"))
    assert [z["name"] for z in store.list_zones("project", PROJECT_ID)] == ["Project zone"]
    assert [z["name"] for z in store.list_zones("job", "VID-AAAAAAAAAAAA")] == ["Job zone"]
    with pytest.raises(ZoneConfigError):
        store.create("job", "../escape", zone_payload())


# ------------------------------------------------------------------- CRUD API
def test_zone_crud_api_and_owner_validation():
    assert client.get("/api/video/zones/project/not-a-video").status_code == 404
    with video_jobs.store._lock:
        video_jobs.store._jobs["VID-AAAAAAAAAAAA"] = {
            "job_id": "VID-AAAAAAAAAAAA", "status": "queued", "created_at": "x",
            "source": {"type": "upload"}, "params": {}, "progress": {},
        }

    created = client.post(
        f"/api/video/zones/job/VID-AAAAAAAAAAAA", json=zone_payload(),
    )
    assert created.status_code == 201
    zone = created.json()
    zone_id = zone["zone_id"]

    listing = client.get("/api/video/zones/job/VID-AAAAAAAAAAAA").json()
    assert listing["count"] == 1
    assert listing["coordinate_system"] == "normalized"
    assert listing["reference_point"] == "bbox_bottom_center"

    fetched = client.get(f"/api/video/zones/job/VID-AAAAAAAAAAAA/{zone_id}")
    assert fetched.status_code == 200
    assert fetched.json()["zone_id"] == zone_id

    updated = client.put(
        f"/api/video/zones/job/VID-AAAAAAAAAAAA/{zone_id}",
        json=zone_payload(name="Edited", enabled=False),
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Edited"
    assert updated.json()["enabled"] is False

    deleted = client.delete(f"/api/video/zones/job/VID-AAAAAAAAAAAA/{zone_id}")
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True
    assert client.get(f"/api/video/zones/job/VID-AAAAAAAAAAAA/{zone_id}").status_code == 404


def test_zone_api_rejects_invalid_geometry_and_duplicates():
    bad = client.post(
        f"/api/video/zones/project/{PROJECT_ID}",
        json=zone_payload(polygon=[[0, 0], [1, 1]]),
    )
    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "VALIDATION_ERROR" or bad.json()["detail"]

    assert client.post(
        f"/api/video/zones/project/{PROJECT_ID}", json=zone_payload(),
    ).status_code == 201
    duplicate = client.post(
        f"/api/video/zones/project/{PROJECT_ID}", json=zone_payload(name="DANGER"),
    )
    assert duplicate.status_code == 409


# --------------------------------------------------------------- job processing
def test_intrusions_are_deduplicated_and_reentry_creates_new_event(tmp_path, monkeypatch):
    job, _ = make_job(tmp_path)
    create_zone("job", job["job_id"])
    frames = [
        [(1, INSIDE_BBOX)], [(1, INSIDE_BBOX)], [(1, INSIDE_BBOX)],
        [(1, OUTSIDE_BBOX)], [(1, INSIDE_BBOX)], [(1, INSIDE_BBOX)],
        [(1, OUTSIDE_BBOX)], [(1, OUTSIDE_BBOX)],
    ]
    finished = run_job(job, SequenceRunner(frames), monkeypatch)
    assert finished["status"] == "completed"

    result = client.get(f"/api/video/jobs/{job['job_id']}/result").json()
    assert result["summary"]["max_risk_score"] == 20
    assert result["intrusions"]["risk_integration"] == "separate_signal"
    assert result["summary"]["hazard_zone_events"] == 2
    assert result["summary"]["intruding_tracks"] == 1
    assert result["summary"]["zones_with_intrusions"] == 1

    first, second = result["intrusions"]["events"]
    assert (first["start_frame"], first["end_frame"], first["sampled_frame_count"]) == (0, 2, 3)
    assert first["duration_seconds"] == 0.2
    assert (second["start_frame"], second["end_frame"], second["sampled_frame_count"]) == (4, 5, 2)
    assert first["zone_id"] == second["zone_id"]
    assert first["event_id"] != second["event_id"]

    by_zone = result["hazard_zones"]["by_zone"][0]
    assert by_zone["intrusion_events"] == 2
    assert by_zone["intruding_tracks"] == [1]
    assert by_zone["sampled_frame_observations"] == 5
    assert by_zone["first_intrusion_frame"] == 0
    assert by_zone["last_intrusion_frame"] == 5

    evidence = first["evidence_file"]
    assert evidence and first["evidence_url"].endswith(evidence)
    assert client.get(first["evidence_url"]).status_code == 200


def test_disabled_and_multiple_zones_are_handled(tmp_path, monkeypatch):
    job, _ = make_job(tmp_path)
    hazard_zones.store.replace_all("job", job["job_id"], [
        zone_payload(name="Disabled", enabled=False),
        zone_payload(name="Overlap A"),
        zone_payload(name="Overlap B", polygon=[[0.0, 0.0], [0.8, 0.0], [0.8, 1.0], [0.0, 1.0]]),
    ])
    finished = run_job(job, StaticRunner(), monkeypatch)
    assert finished["status"] == "completed"
    result = client.get(f"/api/video/jobs/{job['job_id']}/result").json()

    assert result["hazard_zones"]["configured_count"] == 3
    assert result["hazard_zones"]["enabled_count"] == 2
    assert result["intrusions"]["total_events"] == 2
    assert result["intrusions"]["unique_zones"] == 2
    assert {z["name"] for z in result["hazard_zones"]["by_zone"] if z["intrusion_events"]} == {
        "Overlap A", "Overlap B",
    }
    disabled = next(z for z in result["hazard_zones"]["by_zone"] if z["name"] == "Disabled")
    assert disabled["intrusion_events"] == 0


def test_project_zone_fallback_and_job_override(tmp_path, monkeypatch):
    project_zone = hazard_zones.store.create("project", PROJECT_ID, zone_payload(name="Project"))

    job, _ = make_job(tmp_path)
    finished = run_job(job, StaticRunner(), monkeypatch)
    result = client.get(f"/api/video/jobs/{job['job_id']}/result").json()
    assert result["hazard_zones"]["source"] == "project"
    assert result["hazard_zones"]["owner_id"] == PROJECT_ID
    assert [z["zone_id"] for z in result["hazard_zones"]["zones"]] == [project_zone["zone_id"]]
    assert result["intrusions"]["total_events"] == 1

    override_job, _ = make_job(tmp_path)
    override_zone = hazard_zones.store.create(
        "job", override_job["job_id"], zone_payload(name="Job override", enabled=False),
    )
    finished = run_job(override_job, StaticRunner(), monkeypatch)
    result = client.get(f"/api/video/jobs/{override_job['job_id']}/result").json()
    assert result["hazard_zones"]["source"] == "job"
    assert [z["zone_id"] for z in result["hazard_zones"]["zones"]] == [override_zone["zone_id"]]
    assert result["intrusions"]["total_events"] == 0


def test_no_zones_is_additive_and_non_intrusive(tmp_path, monkeypatch):
    job, _ = make_job(tmp_path)
    finished = run_job(job, StaticRunner(), monkeypatch)
    assert finished["status"] == "completed"
    result = client.get(f"/api/video/jobs/{job['job_id']}/result").json()
    assert result["hazard_zones"]["source"] == "none"
    assert result["hazard_zones"]["enabled_count"] == 0
    assert result["intrusions"]["total_events"] == 0
    assert result["summary"]["max_risk_score"] == 20
    assert result["summary"]["unique_tracks"] == 1
    assert any("No enabled hazard zones" in line for line in result["limitations"])


def test_missing_bbox_is_skipped_and_does_not_crash(tmp_path, monkeypatch):
    job, _ = make_job(tmp_path)
    create_zone("job", job["job_id"])
    finished = run_job(job, NoBBoxRunner(), monkeypatch)
    assert finished["status"] == "completed"
    result = client.get(f"/api/video/jobs/{job['job_id']}/result").json()
    assert result["intrusions"]["total_events"] == 0


def test_no_worker_detections_produces_no_intrusions(tmp_path, monkeypatch):
    job, _ = make_job(tmp_path)
    create_zone("job", job["job_id"])
    finished = run_job(job, EmptyRunner(), monkeypatch)
    assert finished["status"] == "completed"
    result = client.get(f"/api/video/jobs/{job['job_id']}/result").json()
    assert result["intrusions"]["total_events"] == 0
    assert result["hazard_zones"]["by_zone"][0]["intrusion_events"] == 0


def test_two_intruding_tracks_create_separate_events(tmp_path, monkeypatch):
    job, _ = make_job(tmp_path, frames=3)
    create_zone("job", job["job_id"])
    frames = [
        [(1, INSIDE_BBOX), (2, INSIDE_BBOX)],
        [(1, INSIDE_BBOX), (2, INSIDE_BBOX)],
        [(1, INSIDE_BBOX), (2, INSIDE_BBOX)],
    ]
    finished = run_job(job, SequenceRunner(frames), monkeypatch)
    assert finished["status"] == "completed"
    result = client.get(f"/api/video/jobs/{job['job_id']}/result").json()
    assert result["intrusions"]["total_events"] == 2
    assert result["intrusions"]["unique_tracks"] == 2
    assert sorted(event["track_id"] for event in result["intrusions"]["events"]) == [1, 2]
    assert result["hazard_zones"]["by_zone"][0]["sampled_frame_observations"] == 6


def test_upload_accepts_inline_zone_configuration(tmp_path):
    avi = make_avi(tmp_path / "inline.avi", frames=4)
    response = client.post(
        "/api/video/jobs",
        files={"file": (avi.name, io.BytesIO(avi.read_bytes()), "video/x-msvideo")},
        data={"zones": json.dumps([zone_payload(name="Uploaded zone")])},
    )
    assert response.status_code == 202
    job_id = response.json()["job_id"]
    finished = wait_terminal(job_id)
    assert finished["status"] == "completed"

    zones = client.get(f"/api/video/zones/job/{job_id}").json()
    assert zones["count"] == 1
    assert zones["zones"][0]["name"] == "Uploaded zone"
    result = client.get(f"/api/video/jobs/{job_id}/result").json()
    assert result["hazard_zones"]["source"] == "job"
    assert result["intrusions"]["total_events"] == 1


def test_project_job_accepts_inline_zone_configuration():
    response = client.post(
        "/api/video/jobs/from-project",
        json={
            "video_id": PROJECT_ID,
            "frame_stride": 1000,
            "max_frames": 1,
            "zones": [zone_payload(name="Project inline")],
        },
    )
    assert response.status_code == 202
    job_id = response.json()["job_id"]
    finished = wait_terminal(job_id)
    assert finished["status"] == "completed"

    zones = client.get(f"/api/video/zones/job/{job_id}").json()
    assert zones["count"] == 1
    result = client.get(f"/api/video/jobs/{job_id}/result").json()
    assert result["hazard_zones"]["source"] == "job"
    assert result["hazard_zones"]["zones"][0]["name"] == "Project inline"


def test_upload_rejects_invalid_inline_zone_json(tmp_path):
    avi = make_avi(tmp_path / "bad-zones.avi", frames=2)
    response = client.post(
        "/api/video/jobs",
        files={"file": (avi.name, io.BytesIO(avi.read_bytes()), "video/x-msvideo")},
        data={"zones": "not-json"},
    )
    assert response.status_code == 422
    assert client.get("/api/video/jobs").json()["count"] == 0


def test_deleting_job_removes_job_zone_configuration(tmp_path):
    job, _ = make_job(tmp_path)
    create_zone("job", job["job_id"])
    config = hazard_zones.store.config_path("job", job["job_id"])
    assert config.exists()
    assert client.delete(f"/api/video/jobs/{job['job_id']}").status_code == 200
    assert not config.exists()
