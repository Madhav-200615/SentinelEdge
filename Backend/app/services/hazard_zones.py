"""Persistent hazard-zone configuration and polygon geometry.

Zones are stored outside the project tree under ``AI_SENTINEL_ZONES_DIR``.
Polygons use normalized image coordinates in the inclusive range 0..1.

Supports scope-based zones (global/site/camera) and legacy owner-based zones
(project/job) for backward compatibility. Effective zones for a job are:
enabled global + enabled site-matching + enabled camera-matching + legacy
job-owner + legacy project-owner (when source video_id matches).
"""

from __future__ import annotations

import json
import math
import os
import re
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Optional

from app.config import HAZARD_ZONES_DIR, HAZARD_ZONE_MAX_ZONES

OWNER_TYPES = {"project", "job", "global", "site", "camera"}
SCOPES = {"global", "site", "camera"}
COORDINATE_SYSTEM = "normalized"
REFERENCE_POINT = "bbox_bottom_center"
OWNER_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
ZONE_ID_RE = re.compile(r"^HZ-[0-9A-F]{12}$")
_ZONE_MAX_POINTS = 64
_ZONE_MIN_POINTS = 3


class ZoneConfigError(Exception):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _finite_number(value: Any) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _orientation(a: list[float], b: list[float], c: list[float]) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _on_segment(a: list[float], b: list[float], p: list[float]) -> bool:
    return (
        min(a[0], b[0]) <= p[0] <= max(a[0], b[0])
        and min(a[1], b[1]) <= p[1] <= max(a[1], b[1])
        and abs(_orientation(a, b, p)) <= 1e-12
    )


def _segments_intersect(a: list[float], b: list[float], c: list[float], d: list[float]) -> bool:
    o1 = _orientation(a, b, c)
    o2 = _orientation(a, b, d)
    o3 = _orientation(c, d, a)
    o4 = _orientation(c, d, b)
    if ((o1 > 1e-12 and o2 < -1e-12) or (o1 < -1e-12 and o2 > 1e-12)) and (
        (o3 > 1e-12 and o4 < -1e-12) or (o3 < -1e-12 and o4 > 1e-12)
    ):
        return True
    if abs(o1) <= 1e-12 and _on_segment(a, b, c):
        return True
    if abs(o2) <= 1e-12 and _on_segment(a, b, d):
        return True
    if abs(o3) <= 1e-12 and _on_segment(c, d, a):
        return True
    if abs(o4) <= 1e-12 and _on_segment(c, d, b):
        return True
    return False


def _polygon_has_self_intersection(polygon: list[list[float]]) -> bool:
    count = len(polygon)
    for i in range(count):
        a, b = polygon[i], polygon[(i + 1) % count]
        for j in range(i + 1, count):
            if j == i or (j + 1) % count == i or (i + 1) % count == j:
                continue
            c, d = polygon[j], polygon[(j + 1) % count]
            if _segments_intersect(a, b, c, d):
                return True
    return False


def _polygon_area(polygon: list[list[float]]) -> float:
    total = 0.0
    for i, point in enumerate(polygon):
        nxt = polygon[(i + 1) % len(polygon)]
        total += point[0] * nxt[1] - nxt[0] * point[1]
    return abs(total) / 2.0


def point_in_polygon(point: list[float] | tuple[float, float],
                     polygon: list[list[float]] | list[tuple[float, float]]) -> bool:
    if len(polygon) < 3:
        return False
    x, y = float(point[0]), float(point[1])
    inside = False
    for i, current in enumerate(polygon):
        previous = polygon[i - 1]
        if _on_segment(previous, current, [x, y]):
            return True
        xi, yi = float(current[0]), float(current[1])
        xj, yj = float(previous[0]), float(previous[1])
        if (yi > y) != (yj > y):
            crossing_x = (xj - xi) * (y - yi) / (yj - yi) + xi
            if x < crossing_x:
                inside = not inside
    return inside


def bottom_center_reference(bbox: Iterable[float], width: int, height: int) -> tuple[list[float], list[float]]:
    values = [float(value) for value in bbox]
    if len(values) != 4 or width <= 0 or height <= 0:
        raise ValueError("bbox and frame dimensions must be valid")
    x1, y1, x2, y2 = values
    if not all(math.isfinite(value) for value in values):
        raise ValueError("bbox contains a non-finite value")
    pixel = [(x1 + x2) / 2.0, y2]
    normalized = [pixel[0] / float(width), pixel[1] / float(height)]
    return normalized, pixel


def _normalize_scope(payload: dict[str, Any], owner_type: str, owner_id: str) -> tuple[str | None, str | None, str | None]:
    scope = payload.get("scope")
    site_id = payload.get("site_id")
    camera_id = payload.get("camera_id")
    if scope is not None:
        scope = str(scope).strip().lower()
        if scope not in SCOPES:
            raise ZoneConfigError(422, "INVALID_ZONE_SCOPE", "Scope must be global, site, or camera.")
    # Legacy mapping for old owner-based zones
    if scope is None:
        if owner_type == "global":
            scope = "global"
        elif owner_type == "site":
            scope = "site"
            site_id = site_id or owner_id
        elif owner_type == "camera":
            scope = "camera"
            camera_id = camera_id or owner_id
        else:
            scope = None  # legacy project/job
    site_id = str(site_id).strip() if site_id is not None and str(site_id).strip() else None
    camera_id = str(camera_id).strip() if camera_id is not None and str(camera_id).strip() else None
    if scope == "global":
        site_id, camera_id = None, None
    elif scope == "site":
        if not site_id:
            raise ZoneConfigError(422, "INVALID_ZONE_SCOPE", "Site scope requires site_id.")
        camera_id = None
    elif scope == "camera":
        if not camera_id:
            raise ZoneConfigError(422, "INVALID_ZONE_SCOPE", "Camera scope requires camera_id.")
    return scope, site_id, camera_id


def _validate_zone_payload(payload: Any, *, zone_id: Optional[str] = None,
                           owner_type: str = "job", owner_id: str = "") -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ZoneConfigError(422, "INVALID_ZONE", "Zone must be an object.")
    name = str(payload.get("name") or "").strip()
    if not name:
        raise ZoneConfigError(422, "INVALID_ZONE_NAME", "Zone name is required.")
    if len(name) > 120:
        raise ZoneConfigError(422, "INVALID_ZONE_NAME", "Zone name must be 120 characters or fewer.")
    if any(ord(char) < 32 for char in name):
        raise ZoneConfigError(422, "INVALID_ZONE_NAME", "Zone name contains control characters.")

    enabled = payload.get("enabled", True)
    if not isinstance(enabled, bool):
        raise ZoneConfigError(422, "INVALID_ZONE", "Zone 'enabled' must be a boolean.")

    coordinate_system = str(payload.get("coordinate_system") or COORDINATE_SYSTEM)
    if coordinate_system != COORDINATE_SYSTEM:
        raise ZoneConfigError(422, "INVALID_COORDINATE_SYSTEM", "Only normalized coordinates (0..1) are supported.")

    raw_polygon = payload.get("polygon")
    if not isinstance(raw_polygon, (list, tuple)):
        raise ZoneConfigError(422, "INVALID_ZONE_POLYGON", "Zone polygon must be a list of points.")
    if not (_ZONE_MIN_POINTS <= len(raw_polygon) <= _ZONE_MAX_POINTS):
        raise ZoneConfigError(422, "INVALID_ZONE_POLYGON", f"Zone polygon must contain between {_ZONE_MIN_POINTS} and {_ZONE_MAX_POINTS} points.")

    polygon: list[list[float]] = []
    for raw_point in raw_polygon:
        if not isinstance(raw_point, (list, tuple)) or len(raw_point) != 2:
            raise ZoneConfigError(422, "INVALID_ZONE_POLYGON", "Each polygon point must be [x, y].")
        x = _finite_number(raw_point[0])
        y = _finite_number(raw_point[1])
        if x is None or y is None:
            raise ZoneConfigError(422, "INVALID_ZONE_POLYGON", "Polygon coordinates must be finite numbers.")
        if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
            raise ZoneConfigError(422, "INVALID_ZONE_POLYGON", "Normalized polygon coordinates must be between 0.0 and 1.0.")
        polygon.append([x, y])

    if any(polygon[i] == polygon[(i + 1) % len(polygon)] for i in range(len(polygon))):
        raise ZoneConfigError(422, "INVALID_ZONE_POLYGON", "Polygon must not repeat adjacent points.")
    if _polygon_area(polygon) <= 1e-9:
        raise ZoneConfigError(422, "INVALID_ZONE_POLYGON", "Polygon must enclose a non-zero area.")
    if _polygon_has_self_intersection(polygon):
        raise ZoneConfigError(422, "INVALID_ZONE_POLYGON", "Polygon must not self-intersect.")

    scope, site_id, camera_id = _normalize_scope(payload, owner_type, owner_id)
    timestamp = now_iso()
    result = {
        "zone_id": zone_id or f"HZ-{uuid.uuid4().hex[:12].upper()}",
        "name": name,
        "polygon": polygon,
        "enabled": enabled,
        "coordinate_system": COORDINATE_SYSTEM,
        "updated_at": timestamp,
        "scope": scope,  # None for legacy project/job
        "site_id": site_id,
        "camera_id": camera_id,
    }
    if zone_id is None:
        result["created_at"] = timestamp
    return result


class HazardZoneStore:
    def __init__(self, zones_dir: Path = HAZARD_ZONES_DIR, max_zones: int = HAZARD_ZONE_MAX_ZONES):
        self.zones_dir = Path(zones_dir)
        self.max_zones = int(max_zones)
        self._lock = threading.RLock()

    def _validate_owner(self, owner_type: str, owner_id: str) -> tuple[str, str]:
        if owner_type not in OWNER_TYPES:
            raise ZoneConfigError(422, "INVALID_ZONE_OWNER", "Owner type must be project, job, global, site, or camera.")
        owner_id = str(owner_id or "")
        if owner_type == "global":
            owner_id = owner_id or "global"
        if not OWNER_ID_RE.match(owner_id):
            raise ZoneConfigError(422, "INVALID_ZONE_OWNER", "Invalid zone owner identifier.")
        return owner_type, owner_id

    def _owner_dir(self, owner_type: str, owner_id: str) -> Path:
        owner_type, owner_id = self._validate_owner(owner_type, owner_id)
        base = self.zones_dir / owner_type
        base.mkdir(parents=True, exist_ok=True)
        target = base / owner_id
        if target.resolve().parent != base.resolve():
            raise ZoneConfigError(422, "INVALID_ZONE_OWNER", "Invalid zone owner path.")
        return target

    def config_path(self, owner_type: str, owner_id: str) -> Path:
        return self._owner_dir(owner_type, owner_id) / "zones.json"

    def exists(self, owner_type: str, owner_id: str) -> bool:
        try:
            return self.config_path(owner_type, owner_id).is_file()
        except ZoneConfigError:
            return False

    def _empty(self, owner_type: str, owner_id: str) -> dict[str, Any]:
        return {
            "version": 2,
            "owner_type": owner_type,
            "owner_id": owner_id,
            "coordinate_system": COORDINATE_SYSTEM,
            "reference_point": REFERENCE_POINT,
            "updated_at": None,
            "zones": [],
        }

    def _load(self, owner_type: str, owner_id: str) -> dict[str, Any]:
        path = self.config_path(owner_type, owner_id)
        if not path.exists():
            return self._empty(owner_type, owner_id)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise ZoneConfigError(500, "ZONE_CONFIG_CORRUPT", f"Stored zone configuration is unreadable: {exc}")
        if not isinstance(data, dict) or not isinstance(data.get("zones"), list):
            raise ZoneConfigError(500, "ZONE_CONFIG_CORRUPT", "Stored zone configuration is invalid.")
        if data.get("owner_type") != owner_type or data.get("owner_id") != owner_id:
            # tolerate legacy minor mismatch? no, keep strict
            raise ZoneConfigError(500, "ZONE_CONFIG_CORRUPT", "Stored zone configuration owner does not match.")
        seen_ids: set[str] = set()
        normalized_zones = []
        for index, zone in enumerate(data["zones"]):
            if not isinstance(zone, dict):
                raise ZoneConfigError(500, "ZONE_CONFIG_CORRUPT", f"Stored zone {index} is not an object.")
            zone_id = zone.get("zone_id")
            if not isinstance(zone_id, str) or not ZONE_ID_RE.match(zone_id) or zone_id in seen_ids:
                raise ZoneConfigError(500, "ZONE_CONFIG_CORRUPT", f"Stored zone {index} has an invalid id.")
            try:
                validated = _validate_zone_payload(zone, zone_id=zone_id, owner_type=owner_type, owner_id=owner_id)
                validated["created_at"] = zone.get("created_at", validated["updated_at"])
                # preserve legacy fields not in schema
                for k in ("description",):
                    if k in zone and k not in validated:
                        validated[k] = zone[k]
                normalized_zones.append(validated)
            except ZoneConfigError as exc:
                raise ZoneConfigError(500, "ZONE_CONFIG_CORRUPT", f"Stored zone {index} is invalid: {exc.message}") from exc
            seen_ids.add(zone_id)
        data["zones"] = normalized_zones
        data.setdefault("version", 2)
        data.setdefault("coordinate_system", COORDINATE_SYSTEM)
        data.setdefault("reference_point", REFERENCE_POINT)
        return data

    def _write(self, owner_type: str, owner_id: str, zones: list[dict[str, Any]]) -> dict[str, Any]:
        owner_type, owner_id = self._validate_owner(owner_type, owner_id)
        if len(zones) > self.max_zones:
            raise ZoneConfigError(422, "TOO_MANY_ZONES", f"At most {self.max_zones} zones are allowed per owner.")
        data = self._empty(owner_type, owner_id)
        data["updated_at"] = now_iso()
        data["zones"] = zones
        target = self.config_path(owner_type, owner_id)
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix=".zones-", suffix=".tmp", dir=target.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, target)
        except Exception:
            try:
                os.unlink(temporary)
            except OSError:
                pass
            raise
        return data

    @staticmethod
    def _public(data: dict[str, Any], *, include_count: bool = False) -> dict[str, Any]:
        result = dict(data)
        result["zones"] = [dict(zone) for zone in data.get("zones", [])]
        if include_count:
            result["count"] = len(result["zones"])
        return result

    def list_config(self, owner_type: str, owner_id: str) -> dict[str, Any]:
        with self._lock:
            return self._public(self._load(owner_type, owner_id), include_count=True)

    def list_all(self) -> dict[str, Any]:
        with self._lock:
            all_zones = []
            for owner_type in sorted(OWNER_TYPES):
                base = self.zones_dir / owner_type
                if not base.exists():
                    continue
                for child in sorted(base.iterdir()):
                    if not child.is_dir():
                        continue
                    cfg_path = child / "zones.json"
                    if not cfg_path.exists():
                        continue
                    try:
                        cfg = self._load(owner_type, child.name)
                    except ZoneConfigError:
                        continue
                    for z in cfg.get("zones", []):
                        item = dict(z)
                        item["owner_type"] = owner_type
                        item["owner_id"] = child.name
                        all_zones.append(item)
            return {"count": len(all_zones), "zones": all_zones}

    def list_zones(self, owner_type: str, owner_id: str, *, enabled_only: bool = False) -> list[dict[str, Any]]:
        with self._lock:
            zones = self._load(owner_type, owner_id)["zones"]
            if enabled_only:
                zones = [zone for zone in zones if zone.get("enabled", True)]
            return [dict(zone) for zone in zones]

    def get_zone(self, owner_type: str, owner_id: str, zone_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            for zone in self._load(owner_type, owner_id)["zones"]:
                if zone.get("zone_id") == zone_id:
                    return dict(zone)
        return None

    def _ensure_unique_name(self, zones: list[dict[str, Any]], name: str, *, ignore_zone_id: Optional[str] = None) -> None:
        folded = name.casefold()
        for zone in zones:
            if zone.get("zone_id") == ignore_zone_id:
                continue
            if str(zone.get("name", "")).casefold() == folded:
                raise ZoneConfigError(409, "DUPLICATE_ZONE_NAME", f"A zone named '{name}' already exists.")

    def replace_all(self, owner_type: str, owner_id: str, payloads: list[Any]) -> dict[str, Any]:
        with self._lock:
            if not isinstance(payloads, list):
                raise ZoneConfigError(422, "INVALID_ZONE", "Zones must be a list.")
            zones: list[dict[str, Any]] = []
            for payload in payloads:
                zone = _validate_zone_payload(payload, owner_type=owner_type, owner_id=owner_id)
                self._ensure_unique_name(zones, zone["name"])
                zones.append(zone)
            return self._public(self._write(owner_type, owner_id, zones), include_count=True)

    def create(self, owner_type: str, owner_id: str, payload: Any) -> dict[str, Any]:
        with self._lock:
            data = self._load(owner_type, owner_id)
            zones = data["zones"]
            if len(zones) >= self.max_zones:
                raise ZoneConfigError(422, "TOO_MANY_ZONES", f"At most {self.max_zones} zones are allowed per owner.")
            zone = _validate_zone_payload(payload, owner_type=owner_type, owner_id=owner_id)
            self._ensure_unique_name(zones, zone["name"])
            zones.append(zone)
            self._write(owner_type, owner_id, zones)
            out = dict(zone)
            out["owner_type"] = owner_type
            out["owner_id"] = owner_id
            return out

    def update(self, owner_type: str, owner_id: str, zone_id: str, payload: Any) -> dict[str, Any]:
        with self._lock:
            if not ZONE_ID_RE.match(str(zone_id or "")):
                raise ZoneConfigError(404, "ZONE_NOT_FOUND", f"Zone '{zone_id}' was not found.")
            data = self._load(owner_type, owner_id)
            zones = data["zones"]
            index = next((i for i, zone in enumerate(zones) if zone.get("zone_id") == zone_id), None)
            if index is None:
                raise ZoneConfigError(404, "ZONE_NOT_FOUND", f"Zone '{zone_id}' was not found.")
            zone = _validate_zone_payload(payload, zone_id=zone_id, owner_type=owner_type, owner_id=owner_id)
            self._ensure_unique_name(zones, zone["name"], ignore_zone_id=zone_id)
            zone["created_at"] = zones[index].get("created_at", zone["updated_at"])
            zones[index] = zone
            self._write(owner_type, owner_id, zones)
            out = dict(zone)
            out["owner_type"] = owner_type
            out["owner_id"] = owner_id
            return out

    def delete(self, owner_type: str, owner_id: str, zone_id: str) -> bool:
        with self._lock:
            data = self._load(owner_type, owner_id)
            zones = data["zones"]
            remaining = [zone for zone in zones if zone.get("zone_id") != zone_id]
            if len(remaining) == len(zones):
                return False
            self._write(owner_type, owner_id, remaining)
            return True

    def delete_owner(self, owner_type: str, owner_id: str) -> bool:
        with self._lock:
            target = self.config_path(owner_type, owner_id)
            if not target.exists():
                return False
            target.unlink()
            try:
                target.parent.rmdir()
            except OSError:
                pass
            return True

    def _collect_enabled(self, owner_type: str, owner_id: str) -> list[dict[str, Any]]:
        if not self.exists(owner_type, owner_id):
            return []
        zones = []
        for z in self._load(owner_type, owner_id).get("zones", []):
            if z.get("enabled", True):
                item = dict(z)
                item["owner_type"] = owner_type
                item["owner_id"] = owner_id
                zones.append(item)
        return zones

    def effective_for_job(self, job: dict[str, Any]) -> dict[str, Any]:
        """Resolve enabled applicable zones for a job.

        Returns dict with zones, sources, identity, and diagnostics. Legacy
        project/job owner zones are included for backward compatibility.
        """
        job_id = str(job.get("job_id") or "")
        source = job.get("source") or {}
        video_id = str(source.get("video_id") or "") if source.get("type") == "project" else ""
        camera_id = str(source.get("camera_id") or video_id or "").strip() or None
        site_id = str(source.get("site_id") or "").strip() or None
        identity_resolved = bool(camera_id or site_id or video_id)

        with self._lock:
            collected: list[dict[str, Any]] = []
            sources: list[dict[str, Any]] = []

            def add(owner_type: str, owner_id: str, label: str):
                zs = self._collect_enabled(owner_type, owner_id)
                if zs:
                    collected.extend(zs)
                    sources.append({"owner_type": owner_type, "owner_id": owner_id, "label": label, "count": len(zs)})

            add("global", "global", "global")
            if site_id:
                add("site", site_id, "site")
            if camera_id:
                add("camera", camera_id, "camera")

            # Legacy compatibility
            if job_id:
                add("job", job_id, "legacy_job")
            if video_id:
                add("project", video_id, "legacy_project")

            # dedupe by zone_id, preserve order
            seen = set()
            zones = []
            for z in collected:
                zid = z.get("zone_id")
                if zid in seen:
                    continue
                seen.add(zid)
                zones.append(z)

        return {
            "zones": zones,
            "count": len(zones),
            "sources": sources,
            "identity": {
                "job_id": job_id,
                "video_id": video_id or None,
                "camera_id": camera_id,
                "site_id": site_id,
                "resolved": identity_resolved,
            },
        }


store = HazardZoneStore()
