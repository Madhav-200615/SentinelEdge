"""Typed API response contracts for the frontend-facing endpoints (Phase B7).

Models use ``extra="allow"`` where the existing payload is intentionally
open-ended, so validation documents the stable fields without dropping data
that earlier clients may already rely on.
"""

from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, ConfigDict


class ErrorInfo(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    detail: Any
    error: ErrorInfo


class HealthResponse(BaseModel):
    status: str
    service: str
    risk_events_file_exists: bool
    risk_summary_file_exists: bool


class VideoSourceItem(BaseModel):
    model_config = ConfigDict(extra="allow")

    video_id: str
    filename: str
    exists: bool
    size_bytes: Optional[int] = None
    camera_id: Optional[str] = None
    site_id: Optional[str] = None


class VideoSourcesResponse(BaseModel):
    videos: list[VideoSourceItem]
    max_upload_mb: int
    allowed_extensions: list[str]
    note: str


class VideoJobResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    job_id: str
    status: str
    created_at: str
    started_at: Optional[str] = None
    finished_at: Optional[str] = None
    source: dict[str, Any]
    params: dict[str, Any]
    video: Optional[dict[str, Any]] = None
    progress: dict[str, Any]
    error: Optional[dict[str, Any]] = None
    result_available: bool
    components: Optional[dict[str, Any]] = None
    risk_model: Optional[dict[str, Any]] = None
    notice: Optional[str] = None
    media_url: str
    annotated_video: Optional[dict[str, Any]] = None
    annotated_url: Optional[str] = None
    processing_seconds: Optional[float] = None


class VideoJobsResponse(BaseModel):
    count: int
    jobs: list[VideoJobResponse]


class ReportHistoryResponse(BaseModel):
    count: int
    total: int
    limit: int
    offset: int
    has_more: bool
    reports: list[dict[str, Any]]


class IncidentListResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    count: int
    total: int
    limit: int
    offset: int
    incidents: list[dict[str, Any]]


class HazardZoneInput(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: str
    polygon: list[list[float]]
    enabled: bool = True
    coordinate_system: str = "normalized"
    scope: Optional[str] = None  # global|site|camera; None for legacy owner-based
    site_id: Optional[str] = None
    camera_id: Optional[str] = None


class HazardZoneResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    zone_id: str
    name: str
    polygon: list[list[float]]
    enabled: bool
    coordinate_system: str
    created_at: str
    updated_at: str
    scope: Optional[str] = None
    site_id: Optional[str] = None
    camera_id: Optional[str] = None
    owner_type: Optional[str] = None
    owner_id: Optional[str] = None


class HazardZoneListResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    version: int
    owner_type: str
    owner_id: str
    coordinate_system: str
    reference_point: str
    updated_at: Optional[str] = None
    count: int
    zones: list[HazardZoneResponse]


class HazardZoneDeleteResponse(BaseModel):
    deleted: bool
    owner_type: str
    owner_id: str
    zone_id: str
