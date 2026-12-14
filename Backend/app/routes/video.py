import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Literal, Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from app.config import (
    ALLOWED_VIDEO_EXTS,
    JOBS_DIR,
    MAX_VIDEO_MB,
    PROJECT_VIDEOS,
    VIDEO_CONF_DEFAULT,
    VIDEO_FRAME_STRIDE_DEFAULT,
    VIDEO_MAX_FRAMES_DEFAULT,
    VIDEO_MEDIA_TYPES,
)
from app.schemas import (
    HazardZoneDeleteResponse,
    HazardZoneInput,
    HazardZoneListResponse,
    HazardZoneResponse,
    VideoJobResponse,
    VideoJobsResponse,
    VideoSourcesResponse,
)
from app.services.hazard_zones import ZoneConfigError, store as zone_store
from app.services.video_jobs import (
    QueueClosedError,
    QueueFullError,
    public_job,
    public_source,
    store as job_store,
)

router = APIRouter(tags=["Video Processing"])

ALLOWED_UPLOAD_MIME_TYPES = {
    "application/mp4",
    "application/octet-stream",
    "application/x-matroska",
    "application/x-msvideo",
    "application/x-mkv",
}

OWNER_TYPES = {"project", "job", "global", "site", "camera"}


class ProjectJobRequest(BaseModel):
    video_id: str
    frame_stride: int = Field(default=VIDEO_FRAME_STRIDE_DEFAULT, ge=1, le=1000)
    max_frames: int = Field(default=VIDEO_MAX_FRAMES_DEFAULT, ge=0, le=200000)
    conf: float = Field(default=VIDEO_CONF_DEFAULT, ge=0.0, le=1.0)
    zones: Optional[list[HazardZoneInput]] = None
    camera_id: Optional[str] = None
    site_id: Optional[str] = None


class ReprocessJobRequest(BaseModel):
    confirm: bool = False
    frame_stride: Optional[int] = Field(default=None, ge=1, le=1000)
    max_frames: Optional[int] = Field(default=None, ge=0, le=200000)
    conf: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    camera_id: Optional[str] = None
    site_id: Optional[str] = None


def _validate_params(frame_stride: int, max_frames: int, conf: float) -> dict:
    if not (1 <= frame_stride <= 1000):
        raise HTTPException(status_code=422, detail="frame_stride must be between 1 and 1000.")
    if not (0 <= max_frames <= 200000):
        raise HTTPException(status_code=422, detail="max_frames must be between 0 and 200000.")
    if not (0.0 <= conf <= 1.0):
        raise HTTPException(status_code=422, detail="conf must be between 0.0 and 1.0.")
    return {"frame_stride": frame_stride, "max_frames": max_frames, "conf": conf}


def _queue_http_error() -> HTTPException:
    return HTTPException(status_code=503, detail="The video processing queue is full. Retry in a few moments.", headers={"Retry-After": "5"})


def _require_queue_capacity() -> None:
    if not job_store.has_capacity():
        raise _queue_http_error()


def _decodable(path: Path) -> bool:
    try:
        import cv2
        cap = cv2.VideoCapture(str(path))
        ok = cap.isOpened()
        cap.release()
        return ok
    except Exception:
        return False


def _safe_filename(raw: str | None) -> str:
    name = (raw or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="A filename is required.")
    if "/" in name or "\\" in name:
        raise HTTPException(status_code=400, detail="Filename must not contain a directory path.")
    if name in {".", ".."} or any(ord(char) < 32 for char in name):
        raise HTTPException(status_code=400, detail="Invalid filename.")
    if len(name) > 255:
        raise HTTPException(status_code=400, detail="Filename is too long.")
    return name


def _zone_http_error(exc: ZoneConfigError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=exc.message)


def _validate_zone_owner(owner_type: str, owner_id: str) -> None:
    if owner_type not in OWNER_TYPES:
        raise HTTPException(status_code=422, detail="Owner type must be project, job, global, site, or camera.")
    if owner_type == "project":
        if owner_id not in PROJECT_VIDEOS:
            raise HTTPException(status_code=404, detail=f"Unknown project video id '{owner_id}'.")
        return
    if owner_type == "job":
        if job_store.get(owner_id) is None:
            raise HTTPException(status_code=404, detail=f"Job '{owner_id}' not found.")
        return
    # global/site/camera: owner_id is an identifier; global normalized to 'global'
    if owner_type == "global" and owner_id != "global":
        raise HTTPException(status_code=422, detail="Global zones must use owner_id 'global'.")


def _parse_upload_zones(raw: str | None) -> Optional[list[dict]]:
    if raw is None:
        return None
    if len(raw) > 100_000:
        raise HTTPException(status_code=422, detail="Inline zone configuration is too large.")
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=422, detail=f"Inline zones are not valid JSON: {exc.msg}.") from exc
    if not isinstance(value, list):
        raise HTTPException(status_code=422, detail="Inline zones must be a JSON list.")
    return value


def _upload_mime_allowed(content_type: str | None) -> bool:
    if not content_type:
        return True
    mime = content_type.split(";", 1)[0].strip().lower()
    return mime.startswith("video/") or mime in ALLOWED_UPLOAD_MIME_TYPES


def _new_upload_temp(ext: str) -> Path:
    JOBS_DIR.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix="_upload_", suffix=ext, dir=JOBS_DIR)
    os.close(fd)
    return Path(name)


def _public_result(result: dict) -> dict:
    if isinstance(result, dict):
        result["source"] = public_source(result.get("source"))
    return result


def _media_path(job_id: str, job: dict) -> Path:
    source = job.get("source") or {}
    kind = source.get("type")
    if kind == "upload":
        base = job_store.job_dir(job_id).resolve()
        raw = source.get("path")
        if not raw:
            raise HTTPException(status_code=404, detail="Video source is unavailable.")
        candidate = Path(str(raw)).resolve()
        if candidate.parent != base or not candidate.name.startswith("source"):
            raise HTTPException(status_code=404, detail="Video source is unavailable.")
    elif kind == "project":
        allowed = PROJECT_VIDEOS.get(str(source.get("video_id") or ""))
        if allowed is None:
            raise HTTPException(status_code=404, detail="Video source is unavailable.")
        raw = source.get("path")
        if not raw or Path(str(raw)).resolve() != allowed.resolve():
            raise HTTPException(status_code=404, detail="Video source is unavailable.")
        candidate = allowed.resolve()
    else:
        raise HTTPException(status_code=404, detail="Video source is unavailable.")
    if not candidate.is_file() or candidate.suffix.lower() not in ALLOWED_VIDEO_EXTS:
        raise HTTPException(status_code=404, detail="Video source is unavailable.")
    return candidate


@router.get("/video/zones")
def list_all_hazard_zones():
    try:
        return zone_store.list_all()
    except ZoneConfigError as exc:
        raise _zone_http_error(exc)


@router.get("/video/zones/{owner_type}/{owner_id}", response_model=HazardZoneListResponse)
def list_hazard_zones(owner_type: str, owner_id: str):
    _validate_zone_owner(owner_type, owner_id)
    try:
        return zone_store.list_config(owner_type, owner_id)
    except ZoneConfigError as exc:
        raise _zone_http_error(exc)


@router.post("/video/zones/{owner_type}/{owner_id}", status_code=201, response_model=HazardZoneResponse)
def create_hazard_zone(owner_type: str, owner_id: str, zone: HazardZoneInput):
    _validate_zone_owner(owner_type, owner_id)
    try:
        return zone_store.create(owner_type, owner_id, zone.model_dump(exclude_none=True))
    except ZoneConfigError as exc:
        raise _zone_http_error(exc)


@router.get("/video/zones/{owner_type}/{owner_id}/{zone_id}", response_model=HazardZoneResponse)
def get_hazard_zone(owner_type: str, owner_id: str, zone_id: str):
    _validate_zone_owner(owner_type, owner_id)
    try:
        zone = zone_store.get_zone(owner_type, owner_id, zone_id)
    except ZoneConfigError as exc:
        raise _zone_http_error(exc)
    if zone is None:
        raise HTTPException(status_code=404, detail=f"Zone '{zone_id}' was not found.")
    return zone


@router.put("/video/zones/{owner_type}/{owner_id}/{zone_id}", response_model=HazardZoneResponse)
def update_hazard_zone(owner_type: str, owner_id: str, zone_id: str, zone: HazardZoneInput):
    _validate_zone_owner(owner_type, owner_id)
    try:
        return zone_store.update(owner_type, owner_id, zone_id, zone.model_dump(exclude_none=True))
    except ZoneConfigError as exc:
        raise _zone_http_error(exc)


@router.delete("/video/zones/{owner_type}/{owner_id}/{zone_id}", response_model=HazardZoneDeleteResponse)
def delete_hazard_zone(owner_type: str, owner_id: str, zone_id: str):
    _validate_zone_owner(owner_type, owner_id)
    try:
        deleted = zone_store.delete(owner_type, owner_id, zone_id)
    except ZoneConfigError as exc:
        raise _zone_http_error(exc)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Zone '{zone_id}' was not found.")
    return {"deleted": True, "owner_type": owner_type, "owner_id": owner_id, "zone_id": zone_id}


@router.get("/video/sources", response_model=VideoSourcesResponse)
def video_sources():
    identities = source_registry.list_identities()
    videos = []
    for video_id, path in PROJECT_VIDEOS.items():
        ident = identities.get(video_id, {})
        videos.append({
            "video_id": video_id,
            "filename": path.name,
            "exists": path.exists(),
            "size_bytes": path.stat().st_size if path.exists() else None,
            "camera_id": ident.get("camera_id"),
            "site_id": ident.get("site_id"),
            "camera_label": ident.get("label"),
        })
    return {
        "videos": videos,
        "max_upload_mb": MAX_VIDEO_MB,
        "allowed_extensions": sorted(ALLOWED_VIDEO_EXTS),
        "note": "Only these allowlisted project videos can be processed by reference; arbitrary paths are rejected.",
    }


@router.get("/video/source-identities")
def list_source_identities():
    identities = source_registry.list_identities()
    # enrich with project metadata
    items = []
    for video_id, ident in identities.items():
        p = PROJECT_VIDEOS.get(video_id)
        items.append({
            **ident,
            "filename": p.name if p else None,
            "exists": bool(p.exists()) if p else False,
            "kind": "project_video" if p else "source",
        })
    return {"count": len(items), "items": sorted(items, key=lambda x: x["video_id"])}


@router.put("/video/source-identities/{video_id}")
def set_source_identity(video_id: str, payload: dict):
    try:
        ident = source_registry.set(
            video_id,
            camera_id=payload.get("camera_id") if "camera_id" in payload else None,
            site_id=payload.get("site_id") if "site_id" in payload else None,
            label=payload.get("label") if "label" in payload else None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"ok": True, "identity": ident}


@router.get("/video/jobs", response_model=VideoJobsResponse)
def list_jobs(limit: int = 50):
    jobs = job_store.list(limit=max(1, min(limit, 500)))
    public_jobs = [public_job(job) for job in jobs]
    return {"count": len(public_jobs), "jobs": public_jobs}


@router.post("/video/jobs", status_code=202, response_model=VideoJobResponse)
async def create_upload_job(
    file: UploadFile = File(...),
    frame_stride: int = Form(VIDEO_FRAME_STRIDE_DEFAULT),
    max_frames: int = Form(VIDEO_MAX_FRAMES_DEFAULT),
    conf: float = Form(VIDEO_CONF_DEFAULT),
    zones: Optional[str] = Form(None),
    camera_id: Optional[str] = Form(None),
    site_id: Optional[str] = Form(None),
):
    _require_queue_capacity()
    params = _validate_params(frame_stride, max_frames, conf)
    inline_zones = _parse_upload_zones(zones)
    filename = _safe_filename(file.filename)
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_VIDEO_EXTS:
        raise HTTPException(status_code=415, detail=f"Unsupported video extension '{ext or 'none'}'. Allowed: {sorted(ALLOWED_VIDEO_EXTS)}.")
    if not _upload_mime_allowed(file.content_type):
        raise HTTPException(status_code=415, detail="Uploaded content is not a video file.")

    tmp: Path | None = None
    job_id: str | None = None
    max_bytes = MAX_VIDEO_MB * 1024 * 1024
    written = 0
    try:
        tmp = _new_upload_temp(ext)
        with tmp.open("wb") as out:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                written += len(chunk)
                if written > max_bytes:
                    raise HTTPException(status_code=413, detail=f"Video exceeds the {MAX_VIDEO_MB} MB upload limit.")
                out.write(chunk)
        await file.close()

        if written == 0:
            raise HTTPException(status_code=400, detail="The uploaded file was empty.")
        if not _decodable(tmp):
            raise HTTPException(status_code=415, detail="Uploaded content is not a decodable video.")

        source = {
            "type": "upload",
            "filename": filename,
            "size_bytes": written,
            "camera_id": (camera_id or "").strip() or None,
            "site_id": (site_id or "").strip() or None,
        }
        try:
            job = job_store.create(source=source, params=params, enqueue=False)
        except QueueClosedError:
            raise _queue_http_error() from None
        job_id = job["job_id"]
        final = job_store.job_dir(job_id) / f"source{ext}"
        shutil.move(str(tmp), str(final))
        tmp = None
        job = job_store.update(job_id, source={**job["source"], "path": str(final)})
        if inline_zones is not None:
            try:
                zone_store.replace_all("job", job_id, inline_zones)
            except ZoneConfigError as exc:
                raise _zone_http_error(exc)
        try:
            job_store.enqueue(job_id)
        except (QueueFullError, QueueClosedError):
            try:
                zone_store.delete_owner("job", job_id)
            except ZoneConfigError:
                pass
            raise _queue_http_error() from None
        return public_job(job)
    except Exception:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
        if job_id is not None:
            job_store.delete(job_id)
        raise
    finally:
        try:
            await file.close()
        except Exception:
            pass


@router.post("/video/jobs/from-project", status_code=202, response_model=VideoJobResponse)
def create_project_job(request: ProjectJobRequest):
    _require_queue_capacity()
    params = _validate_params(request.frame_stride, request.max_frames, request.conf)
    path = PROJECT_VIDEOS.get(request.video_id)
    if path is None:
        raise HTTPException(status_code=404, detail=f"Unknown project video id '{request.video_id}'.")
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"Project video file is missing: {path.name}.")
    if not _decodable(path):
        raise HTTPException(status_code=422, detail=f"Project video is not decodable: {path.name}.")
    ident = source_registry.get(request.video_id)
    camera_id = (request.camera_id or "").strip() or ident.get("camera_id")
    site_id = (request.site_id or "").strip() or ident.get("site_id")
    source = {
        "type": "project",
        "video_id": request.video_id,
        "filename": path.name,
        "path": str(path),
        "camera_id": camera_id,
        "site_id": site_id,
    }
    try:
        job = job_store.create(source=source, params=params, enqueue=False)
    except QueueClosedError:
        raise _queue_http_error() from None
    if request.zones is not None:
        try:
            zone_store.replace_all("job", job["job_id"], [zone.model_dump(exclude_none=True) for zone in request.zones])
        except ZoneConfigError as exc:
            job_store.delete(job["job_id"])
            raise _zone_http_error(exc)
    try:
        job_store.enqueue(job["job_id"])
    except (QueueFullError, QueueClosedError):
        job_store.delete(job["job_id"])
        try:
            zone_store.delete_owner("job", job["job_id"])
        except ZoneConfigError:
            pass
        raise _queue_http_error() from None
    return public_job(job_store.get(job["job_id"]))


@router.get("/video/jobs/{job_id}/media", response_class=FileResponse)
@router.head("/video/jobs/{job_id}/media", response_class=FileResponse, include_in_schema=False)
@router.get("/video/jobs/{job_id}/stream", response_class=FileResponse, include_in_schema=False)
@router.head("/video/jobs/{job_id}/stream", response_class=FileResponse, include_in_schema=False)
def stream_job_media(job_id: str):
    job = job_store.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
    path = _media_path(job_id, job)
    return FileResponse(str(path), media_type=VIDEO_MEDIA_TYPES.get(path.suffix.lower(), "application/octet-stream"), headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@router.get("/video/jobs/{job_id}/annotated", response_class=FileResponse)
@router.head("/video/jobs/{job_id}/annotated", response_class=FileResponse, include_in_schema=False)
def stream_annotated_video(job_id: str):
    job = job_store.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
    annotated = job.get("annotated_video") or {}
    if not isinstance(annotated, dict) or not annotated.get("available"):
        raise HTTPException(status_code=404, detail="No annotated video is available for this job.")
    path = job_store.annotated_path(job_id)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Annotated video artifact is missing.")
    return FileResponse(str(path), media_type="video/mp4", headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@router.get("/video/jobs/{job_id}", response_model=VideoJobResponse)
def get_job(job_id: str):
    job = job_store.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
    return public_job(job)


@router.get("/video/jobs/{job_id}/effective-zones")
def get_effective_zones(job_id: str):
    job = job_store.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
    try:
        effective = zone_store.effective_for_job(job)
    except ZoneConfigError as exc:
        raise _zone_http_error(exc)
    return {
        "job_id": job_id,
        "status": job.get("status"),
        "identity": effective.get("identity", {}),
        "sources": effective.get("sources", []),
        "count": effective.get("count", 0),
        "zones": effective.get("zones", []),
        "reprocess_required_for_existing_completed_jobs": True,
    }


@router.post("/video/jobs/{job_id}/reprocess", status_code=202, response_model=VideoJobResponse)
def reprocess_job(job_id: str, request: ReprocessJobRequest):
    if not request.confirm:
        raise HTTPException(status_code=422, detail="Explicit confirmation is required to reprocess a completed video.")
    original = job_store.get(job_id)
    if original is None:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
    if original.get("status") == "running":
        raise HTTPException(status_code=409, detail="Cannot reprocess a running job. Cancel it first.")
    _require_queue_capacity()

    src = original.get("source") or {}
    params = dict(original.get("params") or {})
    if request.frame_stride is not None or request.max_frames is not None or request.conf is not None:
        params = _validate_params(
            int(request.frame_stride if request.frame_stride is not None else params.get("frame_stride", VIDEO_FRAME_STRIDE_DEFAULT)),
            int(request.max_frames if request.max_frames is not None else params.get("max_frames", VIDEO_MAX_FRAMES_DEFAULT)),
            float(request.conf if request.conf is not None else params.get("conf", VIDEO_CONF_DEFAULT)),
        )

    # Build source for new job without touching original artifacts.
    new_source = {k: v for k, v in src.items() if k != "path"}
    if request.camera_id is not None:
        new_source["camera_id"] = request.camera_id.strip() or None
    if request.site_id is not None:
        new_source["site_id"] = request.site_id.strip() or None

    if src.get("type") == "project":
        video_id = str(src.get("video_id") or "")
        path = PROJECT_VIDEOS.get(video_id)
        if path is None or not path.exists():
            raise HTTPException(status_code=404, detail="Original project video source is unavailable.")
        ident = source_registry.get(video_id)
        new_source["type"] = "project"
        new_source["video_id"] = video_id
        new_source["filename"] = src.get("filename") or path.name
        # explicit request override wins; else registry; else existing source; do not invent
        new_source["camera_id"] = new_source.get("camera_id") or ident.get("camera_id") or src.get("camera_id")
        new_source["site_id"] = new_source.get("site_id") or ident.get("site_id") or src.get("site_id")
        new_source["path"] = str(path)
    elif src.get("type") == "upload":
        raw = src.get("path")
        if not raw:
            raise HTTPException(status_code=404, detail="Original uploaded video source is unavailable.")
        old_path = Path(str(raw))
        if not old_path.exists():
            raise HTTPException(status_code=404, detail="Original uploaded video file is missing; cannot reprocess safely.")
        new_source["type"] = "upload"
        new_source["filename"] = src.get("filename") or old_path.name
    else:
        raise HTTPException(status_code=422, detail="Unsupported source type for reprocessing.")

    try:
        job = job_store.create(source=new_source, params=params, enqueue=False)
    except QueueClosedError:
        raise _queue_http_error() from None
    new_job_id = job["job_id"]
    try:
        if src.get("type") == "upload":
            ext = Path(str(src.get("path"))).suffix.lower() or ".mp4"
            dest = job_store.job_dir(new_job_id) / f"source{ext}"
            shutil.copy2(str(src.get("path")), dest)
            job = job_store.update(new_job_id, source={**job["source"], "path": str(dest)})
        # Preserve legacy job-scoped zones by copying them to new job owner; global/site/camera are resolved dynamically.
        try:
            old_job_zones = zone_store.list_config("job", job_id).get("zones", [])
            if old_job_zones:
                zone_store.replace_all("job", new_job_id, old_job_zones)
        except ZoneConfigError:
            pass
        job_store.enqueue(new_job_id)
    except Exception:
        job_store.delete(new_job_id)
        try:
            zone_store.delete_owner("job", new_job_id)
        except ZoneConfigError:
            pass
        raise
    return public_job(job_store.get(new_job_id))


@router.get("/video/jobs/{job_id}/result")
def get_job_result(job_id: str):
    job = job_store.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
    if job["status"] != "completed":
        raise HTTPException(status_code=409, detail=f"Job is '{job['status']}', no result available yet.")
    path = job_store.result_path(job_id)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Result file is missing.")
    try:
        return JSONResponse(content=_public_result(json.loads(path.read_text(encoding="utf-8"))))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Could not read result: {exc}")


@router.get("/video/jobs/{job_id}/evidence/{name}")
def get_evidence(job_id: str, name: str):
    if job_store.get(job_id) is None:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
    if name != Path(name).name or not name.lower().endswith((".jpg", ".jpeg", ".png")):
        raise HTTPException(status_code=400, detail="Invalid evidence filename.")
    base = job_store.evidence_dir(job_id).resolve()
    path = (base / name).resolve()
    if base != path.parent:
        raise HTTPException(status_code=400, detail="Invalid evidence path.")
    if not path.exists():
        raise HTTPException(status_code=404, detail="Evidence file not found.")
    media = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    return FileResponse(str(path), media_type=media)


@router.post("/video/jobs/{job_id}/cancel", response_model=VideoJobResponse)
def cancel_job(job_id: str):
    job = job_store.cancel(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
    return public_job(job)


@router.delete("/video/jobs/{job_id}")
def delete_job(job_id: str):
    job = job_store.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
    if job["status"] == "running":
        raise HTTPException(status_code=409, detail="Cancel the running job before deleting it.")
    job_store.delete(job_id)
    try:
        zone_store.delete_owner("job", job_id)
    except ZoneConfigError:
        pass
    return {"deleted": True, "job_id": job_id}
