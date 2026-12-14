from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.services import backup_service
from app.services.backup_service import BackupError

router = APIRouter(tags=["Administration"])


class BackupCreateRequest(BaseModel):
    components: Optional[list[Literal["incidents", "zones"]]] = None
    reason: str = Field(default="manual", max_length=200)


def _run(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except BackupError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from None


@router.get("/admin/backups")
def list_backups(limit: int = Query(default=50, ge=1, le=200)):
    backups = _run(backup_service.list_backups, limit=limit)
    return {
        "count": len(backups),
        "backups": backups,
        "note": "Backups include incidents and hazard-zone configuration only. Restore is offline-only via CLI.",
    }


@router.post("/admin/backups", status_code=201)
def create_backup(body: Optional[BackupCreateRequest] = None):
    request = body or BackupCreateRequest()
    return _run(
        backup_service.create_backup,
        components=request.components,
        reason=request.reason,
    )


@router.get("/admin/backups/{backup_id}")
def verify_backup(backup_id: str):
    return _run(backup_service.verify_backup, backup_id)
