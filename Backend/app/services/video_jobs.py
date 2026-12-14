"""Recorded-video job store + background worker (Phase B3).

Design goals:
  * Jobs run off the request thread on a single serial worker, so heavy model
    work never blocks ordinary API requests and two jobs can never mutate the
    shared inference engine at the same time.
  * Every job owns its own directory under JOBS_DIR (uploads, evidence,
    results). Nothing is ever written into canonical project artifacts.
  * Job metadata is persisted to disk so status survives inspection and
    interrupted jobs are reported honestly on restart.
"""

from __future__ import annotations

import copy
import json
import os
import queue
import shutil
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from app import config
from app.config import JOBS_DIR

TERMINAL_STATUSES = {"completed", "failed", "cancelled", "interrupted"}


class QueueFullError(Exception):
    """Raised when the bounded video-job queue has no free slot."""


class QueueClosedError(Exception):
    """Raised when the video-job queue is shutting down."""


def public_source(source: dict[str, Any] | None) -> dict[str, Any] | None:
    """Return a source descriptor without server filesystem paths."""
    if not isinstance(source, dict):
        return source
    return {key: value for key, value in source.items() if key != "path"}


def public_job(job: dict[str, Any]) -> dict[str, Any]:
    """Return a job payload safe for API responses, with media links."""
    public = copy.deepcopy(job)
    public["source"] = public_source(public.get("source"))
    public["media_url"] = f"/api/video/jobs/{public['job_id']}/media"
    annotated = public.get("annotated_video") or {}
    public["annotated_url"] = (
        f"/api/video/jobs/{public['job_id']}/annotated"
        if isinstance(annotated, dict) and annotated.get("available")
        else None
    )
    return public


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class VideoJobStore:
    def __init__(
        self,
        jobs_dir: Path = JOBS_DIR,
        *,
        max_queue_size: int = config.VIDEO_QUEUE_MAX,
        shutdown_timeout: float = config.VIDEO_SHUTDOWN_TIMEOUT_SECONDS,
    ):
        self.jobs_dir = Path(jobs_dir)
        self.max_queue_size = max(1, int(max_queue_size))
        self.shutdown_timeout = max(0.1, float(shutdown_timeout))
        self._lock = threading.RLock()
        self._jobs: dict[str, dict[str, Any]] = {}
        self._cancels: dict[str, threading.Event] = {}
        self._queued: set[str] = set()
        self._queue: "queue.Queue[str]" = queue.Queue()
        self._worker: Optional[threading.Thread] = None
        self._worker_lock = threading.Lock()
        self._shutting_down = False
        self._load_existing()

    # ------------------------------------------------------------------ paths
    def job_dir(self, job_id: str) -> Path:
        return self.jobs_dir / job_id

    def evidence_dir(self, job_id: str) -> Path:
        return self.job_dir(job_id) / "evidence"

    def result_path(self, job_id: str) -> Path:
        return self.job_dir(job_id) / "result.json"

    def annotated_path(self, job_id: str) -> Path:
        return self.job_dir(job_id) / "annotated.mp4"

    def _metadata_path(self, job_id: str) -> Path:
        return self.job_dir(job_id) / "metadata.json"

    # ------------------------------------------------------------ persistence
    def _load_existing(self) -> None:
        for entry in sorted(self.jobs_dir.glob("*/metadata.json")):
            try:
                data = json.loads(entry.read_text(encoding="utf-8"))
            except Exception:
                continue
            jid = data.get("job_id") or entry.parent.name
            if data.get("status") in ("queued", "running"):
                data["status"] = "interrupted"
                data["error"] = {
                    "error": "INTERRUPTED",
                    "message": "Backend restarted while this job was in progress.",
                }
                data["finished_at"] = now_iso()
                try:
                    self._persist(data)
                except OSError:
                    pass
            self._jobs[jid] = data

    def _persist(self, job: dict) -> None:
        path = self._metadata_path(job["job_id"])
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(job, indent=2), encoding="utf-8")
        os.replace(tmp, path)

    # --------------------------------------------------------------- lifecycle
    def create(self, source: dict, params: dict, enqueue: bool = True) -> dict:
        job_id = "VID-" + uuid.uuid4().hex[:12].upper()
        stride = int(params.get("frame_stride") or 1)
        job: dict[str, Any] = {
            "job_id": job_id,
            "status": "queued",
            "created_at": now_iso(),
            "started_at": None,
            "finished_at": None,
            "source": source,
            "params": params,
            "video": None,
            "progress": {
                "frames_processed": 0,
                "frames_decoded": 0,
                "total_frames": None,
                "frames_to_process": None,
                "percent": None,
                "sampled": stride > 1,
                "frame_stride": stride,
            },
            "error": None,
            "result_available": False,
            "components": None,
            "risk_model": None,
            "notice": None,
            "annotated_video": None,
            "processing_seconds": None,
        }
        with self._lock:
            if self._shutting_down:
                raise QueueClosedError("The video job queue is shutting down.")
            if enqueue:
                self._require_capacity_locked()
            self.job_dir(job_id).mkdir(parents=True, exist_ok=True)
            self.evidence_dir(job_id).mkdir(parents=True, exist_ok=True)
            self._jobs[job_id] = job
            self._cancels[job_id] = threading.Event()
            self._persist(job)
            if enqueue:
                self._queued.add(job_id)
                self._queue.put(job_id)
        if enqueue:
            self._ensure_worker()
        return copy.deepcopy(job)

    def _require_capacity_locked(self) -> None:
        if self._shutting_down:
            raise QueueClosedError("The video job queue is shutting down.")
        if len(self._queued) >= self.max_queue_size:
            raise QueueFullError("The video job queue is full.")

    def has_capacity(self) -> bool:
        with self._lock:
            return not self._shutting_down and len(self._queued) < self.max_queue_size

    def queue_status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "max_queue_size": self.max_queue_size,
                "queued": len(self._queued),
                "shutting_down": self._shutting_down,
            }

    def is_shutting_down(self) -> bool:
        with self._lock:
            return self._shutting_down

    def enqueue(self, job_id: str) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None or job.get("status") != "queued" or job_id in self._queued:
                return
            self._require_capacity_locked()
            self._queued.add(job_id)
            self._queue.put(job_id)
        self._ensure_worker()

    def get(self, job_id: str) -> Optional[dict]:
        with self._lock:
            job = self._jobs.get(job_id)
            return copy.deepcopy(job) if job else None

    def list(self, limit: int = 50) -> list[dict]:
        with self._lock:
            jobs = sorted(self._jobs.values(), key=lambda j: j.get("created_at", ""), reverse=True)
            return copy.deepcopy(jobs[:limit])

    def update(self, job_id: str, persist: bool = True, **fields: Any) -> Optional[dict]:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            job.update(fields)
            if persist:
                self._persist(job)
            return copy.deepcopy(job)

    def cancel(self, job_id: str) -> Optional[dict]:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            if job["status"] in TERMINAL_STATUSES:
                return copy.deepcopy(job)
            event = self._cancels.get(job_id)
            if event is not None:
                event.set()
            if job["status"] == "queued":
                job["status"] = "cancelled"
                job["finished_at"] = now_iso()
                self._queued.discard(job_id)
                self._persist(job)
            return copy.deepcopy(job)

    def is_cancelled(self, job_id: str) -> bool:
        event = self._cancels.get(job_id)
        return bool(event is not None and event.is_set())

    def delete(self, job_id: str) -> bool:
        with self._lock:
            job = self._jobs.pop(job_id, None)
            self._cancels.pop(job_id, None)
            self._queued.discard(job_id)
        if job is None:
            return False
        shutil.rmtree(self.job_dir(job_id), ignore_errors=True)
        return True

    # ------------------------------------------------------------------ worker
    def _ensure_worker(self) -> None:
        with self._worker_lock:
            if self._worker is not None and self._worker.is_alive():
                return
            with self._lock:
                if self._shutting_down:
                    return
            self._worker = threading.Thread(target=self._run, name="video-job-worker", daemon=True)
            self._worker.start()

    def _run(self) -> None:
        while True:
            try:
                job_id = self._queue.get(timeout=0.25)
            except queue.Empty:
                with self._lock:
                    if self._shutting_down:
                        return
                continue
            try:
                with self._lock:
                    self._queued.discard(job_id)
                    job = self._jobs.get(job_id)
                    shutting_down = self._shutting_down
                if job is not None and job.get("status") == "queued" and not shutting_down:
                    from app.services import video_processor

                    video_processor.process_job(job_id, self)
            except Exception as exc:  # pragma: no cover - defensive; job marked failed
                with self._lock:
                    job = self._jobs.get(job_id)
                    if job is not None and job["status"] not in TERMINAL_STATUSES:
                        job["status"] = "failed"
                        job["error"] = {"error": "WORKER_ERROR", "message": str(exc)}
                        job["finished_at"] = now_iso()
                        self._persist(job)
            finally:
                self._queue.task_done()

    def shutdown(self) -> dict[str, Any]:
        with self._lock:
            already = self._shutting_down
            self._shutting_down = True
            self._queued.clear()
            running = [
                job_id
                for job_id, job in self._jobs.items()
                if job.get("status") == "running"
            ]
            interrupted = 0
            for job_id, job in self._jobs.items():
                if job.get("status") in TERMINAL_STATUSES:
                    continue
                event = self._cancels.get(job_id)
                if event is not None:
                    event.set()
                if job.get("status") == "queued":
                    job["status"] = "interrupted"
                    job["error"] = {
                        "error": "SHUTDOWN",
                        "message": "Backend shut down before this job started.",
                    }
                    job["finished_at"] = now_iso()
                    self._persist(job)
                    interrupted += 1
            while True:
                try:
                    self._queue.get_nowait()
                    self._queue.task_done()
                except queue.Empty:
                    break
            worker = self._worker
        if worker is not None and worker.is_alive():
            worker.join(timeout=self.shutdown_timeout)
        return {
            "already_shutting_down": already,
            "interrupted_queued": interrupted,
            "cancel_requested_running": len(running),
            "worker_stopped": bool(worker is None or not worker.is_alive()),
        }


store = VideoJobStore()