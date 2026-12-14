"""Report center routes (Phase B4).

Backend-owned `/api/reports/*` namespace. Additive: the existing RAG endpoint
`/api/rag/reports/generate` and its schema/behaviour are untouched.

Trust boundary: Phase B9 requires an authenticated supervisor session. Reports are
generated from local canonical data into a private runtime directory and are
served only by validated report ID; no arbitrary filesystem paths are exposed.
Deploy behind a trusted network boundary and/or an authenticating reverse proxy.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from app.config import REPORT_FORMATS, REPORT_MEDIA_TYPES
from app.schemas import ReportHistoryResponse
from app.services import report_service
from app.services.report_service import ReportError

router = APIRouter(tags=["Reports"])

VALID_RISK_LEVELS = ("LOW", "MEDIUM", "HIGH", "CRITICAL")
MAX_TITLE_LEN = 200


class ReportCreateRequest(BaseModel):
    title: str = "AI-SENTINEL Safety & Risk Assessment Report"
    format: str = "json"
    worker_id: Optional[int] = None
    risk_level: Optional[str] = None
    video_job_id: Optional[str] = None


@router.post("/reports", status_code=201)
def create_report(request: ReportCreateRequest):
    fmt = str(request.format).lower()
    if fmt not in REPORT_FORMATS:
        raise HTTPException(status_code=422, detail=f"format must be one of {list(REPORT_FORMATS)}.")
    title = (request.title or "").strip()
    if not title:
        raise HTTPException(status_code=422, detail="title must not be empty.")
    if len(title) > MAX_TITLE_LEN:
        raise HTTPException(status_code=422, detail=f"title must be at most {MAX_TITLE_LEN} characters.")

    risk_level = None
    if request.risk_level is not None:
        risk_level = str(request.risk_level).upper()
        if risk_level not in VALID_RISK_LEVELS:
            raise HTTPException(status_code=422, detail=f"risk_level must be one of {list(VALID_RISK_LEVELS)}.")

    try:
        return report_service.generate_report(
            title=title,
            format=fmt,
            worker_id=request.worker_id,
            risk_level=risk_level,
            video_job_id=request.video_job_id,
        )
    except ReportError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Report generation failed: {exc}")


@router.get("/reports", response_model=ReportHistoryResponse)
def list_reports(
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    format: Optional[str] = Query(None),
    video_job_id: Optional[str] = Query(None),
):
    fmt = None
    if format is not None:
        fmt = format.lower()
        if fmt not in REPORT_FORMATS:
            raise HTTPException(status_code=422, detail=f"format filter must be one of {list(REPORT_FORMATS)}.")
    reports, total = report_service.store.list_page(
        limit=limit, offset=offset, format=fmt, video_job_id=video_job_id
    )
    return {
        "count": len(reports),
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_more": offset + len(reports) < total,
        "reports": reports,
    }


@router.get("/reports/{report_id}")
def get_report(report_id: str):
    meta = report_service.store.get(report_id)
    if meta is None:
        raise HTTPException(status_code=404, detail=f"Report '{report_id}' was not found.")
    return meta


@router.get("/reports/{report_id}/content")
def get_report_content(report_id: str):
    meta = report_service.store.get(report_id)
    if meta is None:
        raise HTTPException(status_code=404, detail=f"Report '{report_id}' was not found.")
    if meta.get("format") != "json":
        raise HTTPException(
            status_code=409,
            detail=f"Inline content is only available for json reports (this report is '{meta.get('format')}'). Use /download.",
        )
    try:
        content = report_service.read_artifact_json(report_id)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Could not read report content: {exc}")
    if content is None:
        raise HTTPException(status_code=404, detail="Report content file is missing.")
    return JSONResponse(content=content)


@router.get("/reports/{report_id}/download")
def download_report(report_id: str):
    meta = report_service.store.get(report_id)
    if meta is None:
        raise HTTPException(status_code=404, detail=f"Report '{report_id}' was not found.")
    path = report_service.store.artifact_path(report_id)
    if path is None or not Path(path).exists():
        raise HTTPException(status_code=404, detail="Report file is missing.")
    fmt = meta.get("format")
    media_type = REPORT_MEDIA_TYPES.get(fmt, "application/octet-stream")
    filename = (meta.get("file") or {}).get("name") or path.name
    return FileResponse(str(path), media_type=media_type, filename=filename)


@router.delete("/reports/{report_id}")
def delete_report(report_id: str):
    meta = report_service.store.get(report_id)
    if meta is None:
        raise HTTPException(status_code=404, detail=f"Report '{report_id}' was not found.")
    if not report_service.store.delete(report_id):
        raise HTTPException(status_code=404, detail=f"Report '{report_id}' was not found.")
    return {"deleted": True, "report_id": report_id}
