"""Recorded-video processing pipeline (Phase B3).

Genuinely runs the existing project PPE model over decoded video frames.

Inference is delegated to the repo's existing live engine
(``4_CODE/02_PPE_DETECTION/live_stream_inference.py`` -> ``LivePPEInferenceEngine``),
which performs YOLO/ByteTrack worker tracking plus RoI PPE evaluation. That
module is resolved lazily via ``get_runner`` so tests can inject a mock.

Honesty rules enforced here:
  * Progress reflects frames actually decoded/processed (never fabricated).
  * Hazard-zone intrusion uses configured normalized polygons and actual
    ByteTrack worker bboxes; missing tracking data is never invented.
  * Offline components without deployable live models (pose estimation, event
    fusion, canonical risk engine) are reported as UNAVAILABLE, never faked.
  * Video risk uses the existing live PPE heuristic shipped in the repo. It is
    explicitly labeled and is NOT the offline canonical RE-003 risk engine.
  * Hazard-zone intrusions are an additive, separate safety signal and do not
    modify the existing live PPE risk score.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Optional

from app.config import PROJECT_ROOT
from app.services.hazard_zones import (
    ZoneConfigError,
    bottom_center_reference,
    point_in_polygon,
    store as zone_store,
)
from app.services.video_jobs import VideoJobStore, now_iso

try:
    import cv2
except Exception:  # pragma: no cover - cv2 is a hard dependency for this feature
    cv2 = None

try:
    import numpy as np
except Exception:  # pragma: no cover - numpy ships with OpenCV in this project
    np = None

PPE_DIR = PROJECT_ROOT / "4_CODE" / "02_PPE_DETECTION"

PPE_ITEMS = ["helmet", "safety_vest", "gloves", "safety_glasses", "shoes"]

COMPONENTS = {
    "ppe_detection": "available: project checkpoint 5_TRAINED_MODELS/PPE_DETECTION/01_BASELINE/weights/best.pt",
    "worker_tracking": "available: Ultralytics ByteTrack (live, per job)",
    "pose_estimation": "unavailable: only offline POSE-001 artifacts exist, no deployable weights",
    "hazard_zone": "available: configured normalized polygons evaluated with live ByteTrack bottom-center foot points",
    "event_fusion": "unavailable: only offline EF-004 artifacts exist",
    "canonical_risk_engine": "unavailable live: offline RE-003 requires hazard+pose+fusion inputs",
}

RISK_MODEL = {
    "name": "live_ppe_heuristic",
    "source": "4_CODE/02_PPE_DETECTION/live_stream_inference.py",
    "rule": "missing PPE x20 each, capped at 100; levels 60/40/20 (CRITICAL/HIGH/MEDIUM)",
    "note": "This is the repository's existing live/video heuristic and is NOT the offline canonical RE-003 risk engine.",
    "hazard_zone_integration": "separate signal; live PPE scores are not modified by intrusion events",
}

_MAX_EVIDENCE = 60
ANNOTATED_FILENAME = "annotated.mp4"
ANNOTATED_FOURCCS = ("avc1", "mp4v")


def get_runner(conf: float = 0.25):
    """Resolve the real inference runner. Tests monkeypatch this function."""
    if str(PPE_DIR) not in sys.path:
        sys.path.insert(0, str(PPE_DIR))
    from live_stream_inference import LivePPEInferenceEngine

    return LivePPEInferenceEngine(conf_thresh=conf)


def _fail(store: VideoJobStore, job_id: str, error: str, message: str) -> None:
    store.update(
        job_id,
        status="failed",
        error={"error": error, "message": message},
        finished_at=now_iso(),
    )


def _video_meta(cap) -> dict:
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
    duration = round(frame_count / fps, 2) if fps > 0 and frame_count > 0 else None
    return {
        "width": width,
        "height": height,
        "fps": round(fps, 3),
        "frame_count": frame_count or None,
        "duration_seconds": duration,
    }


def _empty_track(track_id: int) -> dict:
    return {
        "track_id": track_id,
        "appearances": 0,
        "max_risk_score": 0,
        "max_risk_level": "LOW",
        "sum_risk_score": 0,
        "ppe_missing_counts": {item: 0 for item in PPE_ITEMS},
        "worst_frame": None,
        "evidence_file": None,
    }


def _timestamp(frame_index: int, fps: float) -> Optional[float]:
    if fps <= 0:
        return None
    return round(frame_index / fps, 3)


def _new_intrusion(event_number: int, zone: dict, track_id: int, frame_index: int,
                   fps: float, normalized_point: list[float], pixel_point: list[float],
                   bbox: list[float], evidence_file: Optional[str]) -> dict:
    timestamp = _timestamp(frame_index, fps)
    return {
        "event_id": f"INT-{event_number:04d}",
        "zone_id": zone["zone_id"],
        "zone_name": zone["name"],
        "track_id": track_id,
        "start_frame": frame_index,
        "end_frame": frame_index,
        "start_time_seconds": timestamp,
        "end_time_seconds": timestamp,
        "duration_seconds": 0.0,
        "sampled_frame_count": 1,
        "start_reference_point_normalized": normalized_point,
        "end_reference_point_normalized": normalized_point,
        "start_reference_point_pixel": pixel_point,
        "end_reference_point_pixel": pixel_point,
        "start_bbox": bbox,
        "end_bbox": bbox,
        "evidence_file": evidence_file,
        "evidence_url": None,
    }


def _cancellation_fields(store: VideoJobStore) -> dict:
    if store.is_shutting_down():
        return {
            "status": "interrupted",
            "error": {
                "error": "SHUTDOWN",
                "message": "Backend shut down while this job was running.",
            },
        }
    return {"status": "cancelled", "error": None}


def _open_annotated_writer(path: Path, fps: float, width: int, height: int):
    """Open a browser-friendly MP4 writer, preferring H.264 (avc1).

    OpenCV builds vary by platform. ``avc1`` is tried first because browsers
    require H.264 for broad MP4 playback; ``mp4v`` is a documented fallback
    when the runtime has no H.264 encoder. The chosen codec is reported in the
    job result instead of being silently assumed.
    """
    if cv2 is None or width <= 0 or height <= 0:
        return None, None
    path.parent.mkdir(parents=True, exist_ok=True)
    requested = os.getenv("AI_SENTINEL_ANNOTATED_FOURCC", "").strip().lower()
    fourccs = (requested,) if requested else ANNOTATED_FOURCCS
    for fourcc in fourccs:
        if len(fourcc) != 4:
            continue
        try:
            path.unlink(missing_ok=True)
            writer = cv2.VideoWriter(
                str(path),
                cv2.VideoWriter_fourcc(*fourcc),
                max(1.0, float(fps or 25.0)),
                (int(width), int(height)),
            )
            if writer.isOpened():
                return writer, fourcc
            writer.release()
        except Exception:
            continue
    path.unlink(missing_ok=True)
    return None, None


def _draw_zone_overlays(frame, zones: list[dict], *, active_zone_ids: set[str] | None = None, frame_index: int = 0):
    """Draw configured hazard-zone polygons on an annotated frame.

    Normal: yellow/orange boundary with subtle fill. Intrusion-active: red
    pulsing fill/boundary and intrusion label. Blinking is frame/time-based in
    the recorded annotated video (not live CCTV).
    """
    if np is None or not zones or frame is None:
        return frame
    try:
        out = frame
        height, width = out.shape[:2]
        overlay = out.copy()
        active_zone_ids = active_zone_ids or set()
        pulse_on = (int(frame_index) // 6) % 2 == 0
        polygons = []
        for zone in zones:
            points = []
            for point in zone.get("polygon") or []:
                if not isinstance(point, (list, tuple)) or len(point) != 2:
                    continue
                try:
                    px = max(0, min(width - 1, int(round(float(point[0]) * width))))
                    py = max(0, min(height - 1, int(round(float(point[1]) * height))))
                except (TypeError, ValueError):
                    continue
                points.append((px, py))
            if len(points) < 3:
                continue
            pts = np.array(points, dtype=np.int32)
            zid = str(zone.get("zone_id") or "")
            active = zid in active_zone_ids
            fill = (40, 40, 220) if active and pulse_on else (30, 30, 120) if active else (60, 90, 20)
            polygons.append((zone, pts, points[0], active, fill))
            cv2.fillPoly(overlay, [pts], fill)
        if not polygons:
            return out
        cv2.addWeighted(overlay, 0.18, out, 0.82, 0, out)
        for zone, pts, anchor, active, _ in polygons:
            border = (60, 60, 255) if active and pulse_on else (90, 90, 220) if active else (232, 214, 85)
            thickness = 3 if active else 2
            cv2.polylines(out, [pts], True, border, thickness, cv2.LINE_AA)
            label = f"{'INTRUSION' if active else 'ZONE'}: {zone.get('name') or zone.get('zone_id')}"
            (lw, lh), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.45, 1)
            x, y = anchor
            bg = (20, 20, 160) if active else (20, 20, 20)
            cv2.rectangle(out, (x, max(0, y - lh - 8)), (x + lw + 8, y), bg, -1)
            cv2.putText(out, label, (x + 4, max(0, y - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255) if active else border, 1, cv2.LINE_AA)
        return out
    except Exception:
        return frame


def _annotated_metadata(
    store: VideoJobStore,
    job_id: str,
    *,
    path: Path,
    codec: Optional[str],
    width: int,
    height: int,
    fps: float,
    frames_written: int,
    annotated_frames: int,
    sampled: bool,
    reason: Optional[str] = None,
) -> dict:
    exists = path.is_file()
    size_bytes = path.stat().st_size if exists else 0
    available = bool(codec and exists and size_bytes > 0 and frames_written > 0)
    return {
        "available": available,
        "url": f"/api/video/jobs/{job_id}/annotated" if available else None,
        "filename": path.name,
        "codec": codec,
        "size_bytes": size_bytes or None,
        "width": width or None,
        "height": height or None,
        "fps": round(float(fps), 3) if fps else None,
        "frames_written": frames_written,
        "annotated_frames": annotated_frames,
        "sampled": bool(sampled),
        "reason": None if available else (reason or "Annotated video could not be encoded by this runtime."),
        "note": (
            "Annotations are drawn only on sampled frames; unsampled frames are written unmodified."
            if available and sampled
            else None
        ),
    }


def process_job(job_id: str, store: VideoJobStore) -> None:
    job = store.get(job_id)
    if job is None:
        return

    if store.is_cancelled(job_id):
        store.update(job_id, finished_at=now_iso(), **_cancellation_fields(store))
        return
    if cv2 is None:
        _fail(store, job_id, "OPENCV_UNAVAILABLE", "OpenCV is not installed in this runtime.")
        return

    store.update(
        job_id,
        status="running",
        started_at=now_iso(),
        components=COMPONENTS,
        risk_model=RISK_MODEL,
    )

    src = Path(job["source"]["path"])
    params = job.get("params") or {}
    stride = max(1, int(params.get("frame_stride") or 1))
    max_frames = int(params.get("max_frames") or 0)
    conf = float(params.get("conf") if params.get("conf") is not None else 0.25)

    try:
        effective = zone_store.effective_for_job(job)
    except ZoneConfigError as exc:
        _fail(store, job_id, exc.code, exc.message)
        return

    configured_zones = effective.get("zones", [])
    enabled_zones = [zone for zone in configured_zones if zone.get("enabled", True)]
    zone_stats = {
        zone["zone_id"]: {
            "zone_id": zone["zone_id"],
            "name": zone["name"],
            "enabled": bool(zone.get("enabled", True)),
            "scope": zone.get("scope"),
            "site_id": zone.get("site_id"),
            "camera_id": zone.get("camera_id"),
            "owner_type": zone.get("owner_type"),
            "owner_id": zone.get("owner_id"),
            "intrusion_events": 0,
            "intruding_tracks": set(),
            "first_intrusion_frame": None,
            "last_intrusion_frame": None,
            "sampled_frame_observations": 0,
            "cumulative_intrusion_seconds": 0.0,
        }
        for zone in configured_zones
    }

    cap = cv2.VideoCapture(str(src))
    if not cap.isOpened():
        _fail(store, job_id, "VIDEO_DECODE_FAILED", f"OpenCV could not open '{src.name}'.")
        return

    meta = _video_meta(cap)
    store.update(job_id, video=meta)

    annotated_path = store.annotated_path(job_id)
    writer, annotated_codec = _open_annotated_writer(
        annotated_path,
        float(meta.get("fps") or 25.0),
        int(meta.get("width") or 0),
        int(meta.get("height") or 0),
    )
    annotated_reason = None
    if writer is None:
        annotated_reason = (
            "OpenCV could not create an MP4 writer for this video in the current runtime."
        )
    annotated_frames_written = 0
    processing_started = time.monotonic()

    frames_to_process: Optional[int] = None
    if meta.get("frame_count"):
        frames_to_process = (int(meta["frame_count"]) + stride - 1) // stride
        if max_frames:
            frames_to_process = min(frames_to_process, max_frames)

    try:
        runner = get_runner(conf=conf)
    except Exception as exc:
        cap.release()
        if writer is not None:
            writer.release()
            writer = None
        annotated_path.unlink(missing_ok=True)
        _fail(store, job_id, "MODEL_UNAVAILABLE", f"Could not load the PPE inference engine: {exc}")
        return

    tracks: dict[int, dict] = {}
    ppe_totals = {
        item: {
            "detected_observations": 0,
            "missing_observations": 0,
            "max_confidence": 0.0,
            "confidence_sum": 0.0,
            "confidence_count": 0,
        }
        for item in PPE_ITEMS
    }
    risk_distribution = {"LOW": 0, "MEDIUM": 0, "HIGH": 0, "CRITICAL": 0}
    global_max_score = 0
    global_best_file: Optional[str] = None
    evidence_count = 0
    processed = 0
    decoded = 0
    errors = 0
    first_error: Optional[str] = None
    cancelled = False
    active_intrusions: dict[tuple[int, str], dict] = {}
    intrusion_events: list[dict] = []
    next_intrusion_number = 1
    fps = float(meta.get("fps") or 0.0)

    def close_intrusion(key: tuple[int, str]) -> None:
        event = active_intrusions.pop(key, None)
        if event is None:
            return
        start = event["start_frame"]
        end = event["end_frame"]
        event["duration_seconds"] = round((end - start) / fps, 3) if fps > 0 else None
        event["end_time_seconds"] = _timestamp(end, fps)
        stats = zone_stats[event["zone_id"]]
        stats["intrusion_events"] += 1
        stats["intruding_tracks"].add(event["track_id"])
        stats["sampled_frame_observations"] += event["sampled_frame_count"]
        stats["cumulative_intrusion_seconds"] += float(event["duration_seconds"] or 0.0)
        first = stats["first_intrusion_frame"]
        stats["first_intrusion_frame"] = start if first is None else min(first, start)
        last = stats["last_intrusion_frame"]
        stats["last_intrusion_frame"] = end if last is None else max(last, end)
        intrusion_events.append(event)

    while True:
        if store.is_cancelled(job_id):
            cancelled = True
            break
        ret, frame = cap.read()
        if not ret:
            break
        frame_index = decoded
        decoded += 1
        if frame_index % stride != 0:
            if writer is not None:
                writer.write(frame)
                annotated_frames_written += 1
            continue
        if max_frames and processed >= max_frames:
            break

        try:
            annotated, evaluations = runner.process_frame(frame)
        except Exception as exc:
            errors += 1
            first_error = first_error or str(exc)
            if writer is not None:
                writer.write(frame)
                annotated_frames_written += 1
            continue

        processed += 1
        active_zone_ids = {k[1] for k in active_intrusions.keys()}
        if annotated is not None:
            annotated = _draw_zone_overlays(annotated, enabled_zones, active_zone_ids=active_zone_ids, frame_index=frame_index)
        if writer is not None:
            writer.write(annotated if annotated is not None else frame)
            annotated_frames_written += 1
        frame_height, frame_width = frame.shape[:2]
        inside_now: set[tuple[int, str]] = set()
        for ev in evaluations or []:
            raw_bbox = ev.get("bbox")
            try:
                track_id = int(ev.get("track_id"))
                if not isinstance(raw_bbox, (list, tuple)) or len(raw_bbox) != 4:
                    raise ValueError("missing bbox")
                normalized_point, pixel_point = bottom_center_reference(
                    raw_bbox, frame_width, frame_height
                )
                bbox = [round(float(value), 3) for value in raw_bbox]
            except (TypeError, ValueError):
                continue

            for zone in enabled_zones:
                if not point_in_polygon(normalized_point, zone.get("polygon") or []):
                    continue
                key = (track_id, zone["zone_id"])
                if key in inside_now:
                    continue
                inside_now.add(key)
                event = active_intrusions.get(key)
                if event is None:
                    evidence_file = None
                    if annotated is not None and evidence_count < _MAX_EVIDENCE:
                        safe_zone_id = str(zone["zone_id"]).replace("/", "-")
                        name = f"intrusion_zone{safe_zone_id}_track{track_id}_frame{frame_index:06d}.jpg"
                        if _save_jpeg(store, job_id, name, annotated):
                            evidence_file = name
                            evidence_count += 1
                    event = _new_intrusion(
                        next_intrusion_number,
                        zone,
                        track_id,
                        frame_index,
                        fps,
                        normalized_point,
                        pixel_point,
                        bbox,
                        evidence_file,
                    )
                    next_intrusion_number += 1
                    if evidence_file:
                        event["evidence_url"] = f"/api/video/jobs/{job_id}/evidence/{evidence_file}"
                    active_intrusions[key] = event
                else:
                    event["end_frame"] = frame_index
                    event["end_reference_point_normalized"] = normalized_point
                    event["end_reference_point_pixel"] = pixel_point
                    event["end_bbox"] = bbox
                    event["sampled_frame_count"] += 1

        for key in list(active_intrusions.keys()):
            if key not in inside_now:
                close_intrusion(key)

        for ev in evaluations or []:
            try:
                track_id = int(ev.get("track_id"))
            except (TypeError, ValueError):
                continue
            score = int(ev.get("risk_score") or 0)
            level = str(ev.get("risk_level") or "LOW").upper()
            if level not in risk_distribution:
                risk_distribution[level] = 0
            risk_distribution[level] += 1

            track = tracks.setdefault(track_id, _empty_track(track_id))
            track["appearances"] += 1
            track["sum_risk_score"] += score
            if score > track["max_risk_score"]:
                track["max_risk_score"] = score
                track["max_risk_level"] = level
                track["worst_frame"] = frame_index
                if annotated is not None and evidence_count < _MAX_EVIDENCE:
                    name = f"track{track_id}_frame{frame_index:06d}_score{score}.jpg"
                    if _save_jpeg(store, job_id, name, annotated):
                        track["evidence_file"] = name
                        evidence_count += 1
            for item in PPE_ITEMS:
                ppe = (ev.get("ppe") or {}).get(item)
                if not isinstance(ppe, dict):
                    continue
                detected = bool(ppe.get("detected", False))
                totals = ppe_totals[item]
                if detected:
                    totals["detected_observations"] += 1
                else:
                    totals["missing_observations"] += 1
                    track["ppe_missing_counts"][item] += 1
                confidence = ppe.get("confidence")
                if isinstance(confidence, (int, float)) and confidence > 0:
                    totals["max_confidence"] = max(totals["max_confidence"], float(confidence))
                    totals["confidence_sum"] += float(confidence)
                    totals["confidence_count"] += 1

            if score > global_max_score and annotated is not None and evidence_count < _MAX_EVIDENCE:
                name = f"top_frame{frame_index:06d}_score{score}.jpg"
                if _save_jpeg(store, job_id, name, annotated):
                    global_max_score = score
                    global_best_file = name
                    evidence_count += 1

        progress = {
            "frames_processed": processed,
            "frames_decoded": decoded,
            "total_frames": meta.get("frame_count"),
            "frames_to_process": frames_to_process,
            "percent": round(processed / frames_to_process * 100, 1) if frames_to_process else None,
            "sampled": stride > 1,
            "frame_stride": stride,
        }
        store.update(job_id, persist=(processed % 10 == 0 or processed == 1), progress=progress)

    cap.release()
    if writer is not None:
        writer.release()
        writer = None
    for key in list(active_intrusions.keys()):
        close_intrusion(key)

    processing_seconds = round(time.monotonic() - processing_started, 2)
    annotated_meta = _annotated_metadata(
        store,
        job_id,
        path=annotated_path,
        codec=annotated_codec,
        width=int(meta.get("width") or 0),
        height=int(meta.get("height") or 0),
        fps=float(meta.get("fps") or 0.0),
        frames_written=annotated_frames_written,
        annotated_frames=processed,
        sampled=stride > 1,
        reason=annotated_reason,
    )

    progress = {
        "frames_processed": processed,
        "frames_decoded": decoded,
        "total_frames": meta.get("frame_count"),
        "frames_to_process": frames_to_process,
        "percent": round(processed / frames_to_process * 100, 1) if frames_to_process else None,
        "sampled": stride > 1,
        "frame_stride": stride,
    }

    if cancelled:
        store.update(
            job_id,
            progress=progress,
            finished_at=now_iso(),
            **_cancellation_fields(store),
        )
        return

    if decoded == 0:
        _fail(store, job_id, "VIDEO_DECODE_FAILED", "No frames could be decoded from this video.")
        return

    if processed == 0 and errors > 0:
        _fail(store, job_id, "INFERENCE_FAILED", first_error or "Inference failed on every sampled frame.")
        return

    workers = []
    for track in tracks.values():
        appearances = track["appearances"] or 1
        workers.append({
            "track_id": track["track_id"],
            "appearances": track["appearances"],
            "max_risk_score": track["max_risk_score"],
            "max_risk_level": track["max_risk_level"],
            "avg_risk_score": round(track["sum_risk_score"] / appearances, 2),
            "ppe_missing_counts": track["ppe_missing_counts"],
            "worst_frame": track["worst_frame"],
            "evidence_file": track["evidence_file"],
        })
    workers.sort(key=lambda w: w["max_risk_score"], reverse=True)

    intrusion_events.sort(key=lambda event: (event["start_frame"], event["zone_id"], event["track_id"]))
    intruding_tracks = sorted({event["track_id"] for event in intrusion_events})
    by_zone = []
    for zone in configured_zones:
        stats = zone_stats[zone["zone_id"]]
        by_zone.append({
            "zone_id": stats["zone_id"],
            "name": stats["name"],
            "enabled": stats["enabled"],
            "scope": stats.get("scope"),
            "site_id": stats.get("site_id"),
            "camera_id": stats.get("camera_id"),
            "owner_type": stats.get("owner_type"),
            "owner_id": stats.get("owner_id"),
            "intrusion_events": stats["intrusion_events"],
            "intruding_tracks": sorted(stats["intruding_tracks"]),
            "first_intrusion_frame": stats["first_intrusion_frame"],
            "last_intrusion_frame": stats["last_intrusion_frame"],
            "sampled_frame_observations": stats["sampled_frame_observations"],
            "cumulative_intrusion_seconds": round(stats["cumulative_intrusion_seconds"], 3),
        })

    ppe_labels = {
        "helmet": "Hardhat",
        "safety_vest": "Safety Vest",
        "gloves": "Gloves",
        "safety_glasses": "Safety Glasses",
        "shoes": "Safety Shoes",
    }
    ppe_summary = []
    for item in PPE_ITEMS:
        totals = ppe_totals[item]
        count = totals["confidence_count"]
        ppe_summary.append({
            "item": item,
            "label": ppe_labels.get(item, item.replace("_", " ").title()),
            "detected_observations": totals["detected_observations"],
            "missing_observations": totals["missing_observations"],
            "max_confidence": round(totals["max_confidence"], 3) if count else None,
            "avg_confidence": round(totals["confidence_sum"] / count, 3) if count else None,
        })

    limitations = [
        "Video risk uses the repository's live PPE heuristic, not the offline canonical RE-003 risk engine.",
        "Pose estimation and event fusion are unavailable live (offline artifacts only).",
        "Person-detection confidence is not exposed by the live engine result payload; PPE confidence is reported where available.",
        "Hazard-zone intrusions are geometric signals from worker foot points, not confirmed safety violations.",
        "Intrusion association depends on ByteTrack track IDs; missed workers or ID switches can split or miss events.",
        "Hazard-zone intrusions are not added to the live PPE risk score; canonical RE-003 scoring remains unchanged.",
    ]
    if annotated_meta["available"]:
        if stride > 1:
            limitations.append(
                "Annotated video draws detections only on sampled frames; unsampled frames are written unmodified."
            )
    else:
        limitations.append(f"Annotated video unavailable: {annotated_meta['reason']}")
    if not enabled_zones:
        limitations.append("No enabled applicable hazard zones were resolved for this video, so intrusion detection was not evaluated.")
    identity = effective.get("identity", {})
    if not identity.get("site_id") and not identity.get("camera_id"):
        limitations.append("Video site/camera identity is unresolved or partial; only enabled global zones and legacy owner-matched zones were applied.")

    result = {
        "job_id": job_id,
        "status": "completed",
        "source": job["source"],
        "video": meta,
        "params": params,
        "processing_seconds": processing_seconds,
        "annotated": annotated_meta,
        "summary": {
            "frames_processed": processed,
            "frames_decoded": decoded,
            "sampled": stride > 1,
            "frame_stride": stride,
            "unique_tracks": len(workers),
            "worker_frames": sum(w["appearances"] for w in workers),
            "max_risk_score": max((w["max_risk_score"] for w in workers), default=0),
            "risk_distribution": risk_distribution,
            "frame_errors": errors,
            "workers": workers,
            "ppe_summary": ppe_summary,
            "hazard_zone_events": len(intrusion_events),
            "intruding_tracks": len(intruding_tracks),
            "zones_with_intrusions": sum(1 for zone in by_zone if zone["intrusion_events"] > 0),
            "processing_seconds": processing_seconds,
        },
        "evidence": {
            "count": evidence_count,
            "top_frame_file": global_best_file,
            "base_url": f"/api/video/jobs/{job_id}/evidence/",
        },
        "hazard_zones": {
            "coordinate_system": "normalized",
            "reference_point": "bbox_bottom_center",
            "configured_count": len(configured_zones),
            "enabled_count": len(enabled_zones),
            "zones": configured_zones,
            "by_zone": by_zone,
            "sources": effective.get("sources", []),
            "identity": effective.get("identity", {}),
            "applied_global_count": sum(1 for z in enabled_zones if z.get("scope") == "global" or z.get("owner_type") == "global"),
            "applied_site_count": sum(1 for z in enabled_zones if z.get("scope") == "site" or z.get("owner_type") == "site"),
            "applied_camera_count": sum(1 for z in enabled_zones if z.get("scope") == "camera" or z.get("owner_type") == "camera"),
        },
        "intrusions": {
            "total_events": len(intrusion_events),
            "unique_tracks": len(intruding_tracks),
            "unique_zones": sum(1 for zone in by_zone if zone["intrusion_events"] > 0),
            "risk_integration": "separate_signal",
            "risk_score_impact": "none: live PPE risk scores do not include hazard-zone intrusions",
            "events": intrusion_events,
        },
        "components": COMPONENTS,
        "risk_model": RISK_MODEL,
        "limitations": limitations,
        "notice": f"{errors} sampled frame(s) failed inference and were skipped." if errors else None,
    }

    store.result_path(job_id).write_text(json.dumps(result, indent=2), encoding="utf-8")
    store.update(
        job_id,
        status="completed",
        progress=progress,
        result_available=True,
        notice=result["notice"],
        annotated_video=annotated_meta,
        processing_seconds=processing_seconds,
        finished_at=now_iso(),
    )


def _save_jpeg(store: VideoJobStore, job_id: str, name: str, frame) -> bool:
    try:
        path = store.evidence_dir(job_id) / name
        return bool(cv2.imwrite(str(path), frame))
    except Exception:
        return False