"""Safe incident and hazard-zone backup/restore (Phase B9).

Backups contain only mutable operational state: the incident SQLite database
and normalized hazard-zone configuration files. Canonical results, datasets,
models, reports, uploaded videos, and evidence are deliberately excluded.

Incident snapshots use SQLite's online backup API. Restore is offline-only:
stop the backend before running the restore CLI. Every restore first creates a
new pre-restore backup and verifies every file and SQLite integrity before
replacing live data.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import shutil
import sqlite3
import sys
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any, Iterable

from app import config
from app.services.incident_store import IncidentError, IncidentStore
from app.services.hazard_zones import OWNER_ID_RE

COMPONENTS = ("incidents", "zones")
BACKUP_ID_RE = re.compile(r"^backup-\d{8}T\d{6}Z-[0-9a-f]{8}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
MANIFEST_VERSION = 1
_LOCK = threading.RLock()


class BackupError(Exception):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _checkpoint_sqlite(path: Path) -> None:
    conn = sqlite3.connect(str(path), timeout=5.0, isolation_level=None)
    try:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        conn.close()


def _integrity_check(path: Path) -> None:
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5.0)
        try:
            result = conn.execute("PRAGMA integrity_check").fetchone()
        finally:
            conn.close()
    except sqlite3.DatabaseError as exc:
        raise BackupError(409, "BACKUP_DB_INVALID", f"SQLite backup is unreadable: {exc}") from exc
    if not result or result[0] != "ok":
        raise BackupError(409, "BACKUP_DB_INVALID", "SQLite backup failed its integrity check.")


def _backup_id() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"backup-{stamp}-{secrets.token_hex(4)}"


def _resolve_backups_dir(backups_dir: Path | None) -> Path:
    root = Path(backups_dir or config.BACKUPS_DIR)
    root.mkdir(parents=True, exist_ok=True)
    return root.resolve()


def _backup_path(backup_id: str, backups_dir: Path | None, *, required: bool) -> Path:
    if not isinstance(backup_id, str) or not BACKUP_ID_RE.fullmatch(backup_id):
        raise BackupError(400, "INVALID_BACKUP_ID", "Invalid backup identifier.")
    root = _resolve_backups_dir(backups_dir)
    candidate = root / backup_id
    if candidate.is_symlink():
        raise BackupError(409, "UNSAFE_BACKUP_PATH", "Backup path must not be a symbolic link.")
    resolved = candidate.resolve()
    if resolved.parent != root:
        raise BackupError(409, "UNSAFE_BACKUP_PATH", "Backup path escapes the backup directory.")
    if required and not resolved.is_dir():
        raise BackupError(404, "BACKUP_NOT_FOUND", "Backup was not found.")
    if not required and resolved.exists():
        raise BackupError(409, "BACKUP_EXISTS", "Backup identifier already exists.")
    return resolved


def _zone_files(zones_dir: Path) -> list[Path]:
    if not zones_dir.exists():
        return []
    files: list[Path] = []
    for owner_type in ("project", "job"):
        base = zones_dir / owner_type
        if not base.is_dir() or base.is_symlink():
            continue
        for owner_dir in sorted(base.iterdir()):
            if owner_dir.is_symlink() or not owner_dir.is_dir():
                continue
            if not OWNER_ID_RE.fullmatch(owner_dir.name):
                continue
            path = owner_dir / "zones.json"
            if path.is_symlink():
                raise BackupError(409, "UNSAFE_ZONE_PATH", "Zone configuration must not be a symbolic link.")
            if path.is_file():
                files.append(path)
    return files


def _relative_zone_path(path: Path, zones_dir: Path) -> str:
    return f"zones/{path.relative_to(zones_dir).as_posix()}"


def _copy_verified(source: Path, destination: Path) -> dict[str, Any]:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.parent / f".{destination.name}.{secrets.token_hex(4)}.tmp"
    try:
        shutil.copyfile(source, temporary)
        with temporary.open("rb") as handle:
            os.fsync(handle.fileno())
        digest = _sha256(temporary)
        size = temporary.stat().st_size
        os.replace(temporary, destination)
    finally:
        if temporary.exists():
            temporary.unlink()
    if _sha256(destination) != digest:
        raise BackupError(500, "BACKUP_WRITE_FAILED", "Backup checksum verification failed.")
    return {"path": destination, "sha256": digest, "size": size}


def _included_components(components: Iterable[str] | None) -> tuple[str, ...]:
    selected = tuple(dict.fromkeys(components or COMPONENTS))
    invalid = [item for item in selected if item not in COMPONENTS]
    if invalid:
        raise BackupError(422, "INVALID_COMPONENT", f"Unknown backup component: {invalid[0]}.")
    return selected


def create_backup(
    *,
    components: Iterable[str] | None = None,
    reason: str | None = None,
    backups_dir: Path | None = None,
    incidents_db: Path | None = None,
    zones_dir: Path | None = None,
    allow_empty: bool = False,
) -> dict[str, Any]:
    with _LOCK:
        selected = _included_components(components)
        root = _resolve_backups_dir(backups_dir)
        backup_id = _backup_id()
        target = _backup_path(backup_id, root, required=False)
        target.mkdir(parents=True, exist_ok=False)
        incidents_path = Path(incidents_db or config.INCIDENTS_DB)
        zones_path = Path(zones_dir or config.HAZARD_ZONES_DIR)
        manifest: dict[str, Any] = {
            "manifest_version": MANIFEST_VERSION,
            "backup_id": backup_id,
            "created_at": _now(),
            "app_version": config.APP_VERSION,
            "reason": (reason or "manual")[:200],
            "components": {},
            "files": [],
        }
        files: list[dict[str, Any]] = []
        try:
            if "incidents" in selected and incidents_path.is_file():
                db_destination = target / "incidents" / "incidents.sqlite3"
                store = IncidentStore(incidents_path)
                try:
                    store.backup(db_destination)
                except IncidentError as exc:
                    raise BackupError(503, "BACKUP_DB_FAILED", f"Incident backup failed: {exc.message}") from exc
                _integrity_check(db_destination)
                record = {
                    "path": db_destination,
                    "sha256": _sha256(db_destination),
                    "size": db_destination.stat().st_size,
                }
                files.append(record)
                manifest["components"]["incidents"] = {
                    "included": True,
                    "file_count": 1,
                    "size": record["size"],
                }

            if "zones" in selected:
                zone_files = _zone_files(zones_path)
                if len(zone_files) > config.BACKUP_MAX_FILES:
                    raise BackupError(413, "BACKUP_TOO_LARGE", "Too many hazard-zone files to back up.")
                zone_records: list[dict[str, Any]] = []
                for source in zone_files:
                    relative = _relative_zone_path(source, zones_path)
                    destination = target / relative
                    record = _copy_verified(source, destination)
                    zone_records.append(record)
                    files.append(record)
                manifest["components"]["zones"] = {
                    "included": bool(zone_records),
                    "file_count": len(zone_records),
                    "size": sum(item["size"] for item in zone_records),
                }

            if not files and not allow_empty:
                raise BackupError(409, "NO_BACKUP_DATA", "No incident database or hazard-zone configuration exists.")
            manifest["files"] = [
                {
                    "path": item["path"].relative_to(target).as_posix(),
                    "sha256": item["sha256"],
                    "size": item["size"],
                }
                for item in files
            ]
            manifest_path = target / "manifest.json"
            temporary = target / ".manifest.tmp"
            temporary.write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
            os.replace(temporary, manifest_path)
            return _summary(manifest, target)
        except Exception:
            shutil.rmtree(target, ignore_errors=True)
            raise


def _safe_manifest_path(root: Path, relative: Any) -> Path:
    if not isinstance(relative, str) or not relative:
        raise BackupError(409, "BACKUP_MANIFEST_INVALID", "Backup manifest contains an invalid file path.")
    pure = PurePosixPath(relative)
    if pure.is_absolute() or ".." in pure.parts or not pure.parts:
        raise BackupError(409, "BACKUP_MANIFEST_INVALID", "Backup manifest path is unsafe.")
    parts = pure.parts
    valid = (
        parts == ("incidents", "incidents.sqlite3")
        or (
            len(parts) == 4
            and parts[0] == "zones"
            and parts[1] in {"project", "job"}
            and OWNER_ID_RE.fullmatch(parts[2])
            and parts[3] == "zones.json"
        )
    )
    if not valid:
        raise BackupError(409, "BACKUP_MANIFEST_INVALID", "Backup manifest contains an unsupported file.")
    candidate = root.joinpath(*parts)
    if candidate.is_symlink():
        raise BackupError(409, "UNSAFE_BACKUP_PATH", "Backup contents must not contain symbolic links.")
    resolved = candidate.resolve()
    try:
        resolved.relative_to(root)
    except ValueError:
        raise BackupError(409, "UNSAFE_BACKUP_PATH", "Backup path escapes the backup directory.") from None
    return resolved


def _load_manifest(backup_id: str, backups_dir: Path | None) -> tuple[Path, dict[str, Any]]:
    root = _backup_path(backup_id, backups_dir, required=True)
    manifest_path = root / "manifest.json"
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise BackupError(409, "BACKUP_MANIFEST_INVALID", "Backup manifest is missing.")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise BackupError(409, "BACKUP_MANIFEST_INVALID", f"Backup manifest is unreadable: {exc}") from exc
    if not isinstance(manifest, dict):
        raise BackupError(409, "BACKUP_MANIFEST_INVALID", "Backup manifest is not an object.")
    if manifest.get("manifest_version") != MANIFEST_VERSION:
        raise BackupError(409, "BACKUP_MANIFEST_INVALID", "Unsupported backup manifest version.")
    if manifest.get("backup_id") != backup_id:
        raise BackupError(409, "BACKUP_MANIFEST_INVALID", "Backup identifier does not match its directory.")
    if not isinstance(manifest.get("files"), list) or not isinstance(manifest.get("components"), dict):
        raise BackupError(409, "BACKUP_MANIFEST_INVALID", "Backup manifest is incomplete.")
    return root, manifest


def verify_backup(backup_id: str, *, backups_dir: Path | None = None) -> dict[str, Any]:
    with _LOCK:
        root, manifest = _load_manifest(backup_id, backups_dir)
        files = manifest["files"]
        if len(files) > config.BACKUP_MAX_FILES:
            raise BackupError(413, "BACKUP_TOO_LARGE", "Backup contains too many files.")
        seen: set[str] = set()
        total_size = 0
        for item in files:
            if not isinstance(item, dict):
                raise BackupError(409, "BACKUP_MANIFEST_INVALID", "Backup file entry is invalid.")
            relative = item.get("path")
            resolved = _safe_manifest_path(root, relative)
            if relative in seen:
                raise BackupError(409, "BACKUP_MANIFEST_INVALID", "Backup manifest contains duplicate paths.")
            seen.add(relative)
            expected_sha = item.get("sha256")
            expected_size = item.get("size")
            if not isinstance(expected_sha, str) or not SHA256_RE.fullmatch(expected_sha):
                raise BackupError(409, "BACKUP_MANIFEST_INVALID", "Backup checksum is invalid.")
            if not isinstance(expected_size, int) or expected_size < 0:
                raise BackupError(409, "BACKUP_MANIFEST_INVALID", "Backup file size is invalid.")
            if not resolved.is_file():
                raise BackupError(409, "BACKUP_FILE_MISSING", f"Backup file is missing: {relative}.")
            if resolved.stat().st_size != expected_size:
                raise BackupError(409, "BACKUP_TAMPERED", f"Backup file size mismatch: {relative}.")
            if _sha256(resolved) != expected_sha:
                raise BackupError(409, "BACKUP_TAMPERED", f"Backup checksum mismatch: {relative}.")
            total_size += expected_size
        incidents_meta = manifest["components"].get("incidents") or {}
        if isinstance(incidents_meta, dict) and incidents_meta.get("included"):
            _integrity_check(_safe_manifest_path(root, "incidents/incidents.sqlite3"))
        return {
            **_summary(manifest, root),
            "verified": True,
            "file_count": len(files),
            "size_bytes": total_size,
        }


def _summary(manifest: dict[str, Any], root: Path) -> dict[str, Any]:
    components = {}
    for name in COMPONENTS:
        meta = manifest.get("components", {}).get(name) or {}
        if isinstance(meta, dict) and meta.get("included"):
            components[name] = {
                "file_count": int(meta.get("file_count") or 0),
                "size_bytes": int(meta.get("size") or 0),
            }
    return {
        "backup_id": manifest.get("backup_id"),
        "created_at": manifest.get("created_at"),
        "app_version": manifest.get("app_version"),
        "reason": manifest.get("reason"),
        "components": components,
        "file_count": len(manifest.get("files") or []),
        "size_bytes": sum(
            int(item.get("size") or 0) for item in manifest.get("files") or [] if isinstance(item, dict)
        ),
    }


def list_backups(*, backups_dir: Path | None = None, limit: int = 50) -> list[dict[str, Any]]:
    root = _resolve_backups_dir(backups_dir)
    results: list[dict[str, Any]] = []
    for path in sorted(root.iterdir(), reverse=True):
        if path.is_symlink() or not path.is_dir() or not BACKUP_ID_RE.fullmatch(path.name):
            continue
        try:
            _, manifest = _load_manifest(path.name, root)
            results.append(_summary(manifest, path))
        except (BackupError, TypeError, ValueError):
            continue
        if len(results) >= max(1, min(limit, 200)):
            break
    return results


def _stage_file(source: Path, target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".restore-", suffix=".tmp", dir=target.parent)
    os.close(fd)
    staged = Path(temporary)
    try:
        shutil.copyfile(source, staged)
        with staged.open("rb") as handle:
            os.fsync(handle.fileno())
        if _sha256(staged) != _sha256(source):
            raise BackupError(500, "RESTORE_WRITE_FAILED", "Staged restore file failed checksum verification.")
    except Exception:
        staged.unlink(missing_ok=True)
        raise
    return staged


def _restore_incidents(root: Path, target_db: Path) -> None:
    source = _safe_manifest_path(root, "incidents/incidents.sqlite3")
    _integrity_check(source)
    target_db.parent.mkdir(parents=True, exist_ok=True)
    staged = _stage_file(source, target_db)
    old = None
    sidecars = [Path(str(target_db) + suffix) for suffix in ("-wal", "-shm")]
    try:
        if target_db.exists():
            _checkpoint_sqlite(target_db)
            old = target_db.with_name(f".{target_db.name}.restore-old-{secrets.token_hex(4)}")
            os.replace(target_db, old)
        for sidecar in sidecars:
            sidecar.unlink(missing_ok=True)
        os.replace(staged, target_db)
    except Exception:
        staged.unlink(missing_ok=True)
        if old is not None and old.exists() and not target_db.exists():
            os.replace(old, target_db)
        raise
    if old is not None:
        old.unlink(missing_ok=True)


def _restore_zones(root: Path, zones_dir: Path, backup_files: list[dict[str, Any]]) -> int:
    if zones_dir.is_symlink():
        raise BackupError(409, "UNSAFE_ZONE_PATH", "Hazard-zone directory must not be a symbolic link.")
    zones_dir.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".zones-restore-", dir=zones_dir.parent))
    old = None
    try:
        restored = 0
        for item in backup_files:
            relative = item["path"]
            if not relative.startswith("zones/"):
                continue
            source = _safe_manifest_path(root, relative)
            destination = staging.joinpath(*PurePosixPath(relative).parts[1:])
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, destination)
            if _sha256(destination) != _sha256(source):
                raise BackupError(500, "RESTORE_WRITE_FAILED", "Staged zone file failed checksum verification.")
            restored += 1
        if zones_dir.exists():
            old = zones_dir.with_name(f".{zones_dir.name}.restore-old-{secrets.token_hex(4)}")
            os.replace(zones_dir, old)
        os.replace(staging, zones_dir)
        if old is not None:
            shutil.rmtree(old, ignore_errors=True)
        return restored
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        if old is not None and old.exists() and not zones_dir.exists():
            os.replace(old, zones_dir)
        raise


def restore_backup(
    backup_id: str,
    *,
    components: Iterable[str] | None = None,
    confirm: bool = False,
    backups_dir: Path | None = None,
    incidents_db: Path | None = None,
    zones_dir: Path | None = None,
) -> dict[str, Any]:
    if not confirm:
        raise BackupError(409, "CONFIRMATION_REQUIRED", "Restore requires explicit confirmation.")
    selected = _included_components(components)
    with _LOCK:
        root, manifest = _load_manifest(backup_id, backups_dir)
        verify_backup(backup_id, backups_dir=root.parent)
        included = {
            name
            for name in COMPONENTS
            if isinstance(manifest["components"].get(name), dict)
            and manifest["components"][name].get("included")
        }
        active = [name for name in selected if name in included]
        if not active:
            raise BackupError(409, "NO_BACKUP_DATA", "Selected backup contains no restorable data.")
        incidents_path = Path(incidents_db or config.INCIDENTS_DB)
        zones_path = Path(zones_dir or config.HAZARD_ZONES_DIR)
        pre_backup = create_backup(
            components=active,
            reason=f"pre-restore:{backup_id}",
            backups_dir=root.parent,
            incidents_db=incidents_path,
            zones_dir=zones_path,
            allow_empty=True,
        )
        restored: dict[str, int] = {}
        if "incidents" in active:
            _restore_incidents(root, incidents_path)
            restored["incidents"] = 1
        if "zones" in active:
            restored["zones"] = _restore_zones(root, zones_path, manifest["files"])
        return {
            "restored": True,
            "backup_id": backup_id,
            "pre_restore_backup_id": pre_backup["backup_id"],
            "components": restored,
        }


def _main() -> int:
    parser = argparse.ArgumentParser(description="AI Sentinel incident/zone backup utility.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    create = subparsers.add_parser("create", help="Create a verified backup.")
    create.add_argument("--components", default="incidents,zones")
    create.add_argument("--reason", default="manual")

    subparsers.add_parser("list", help="List available backups.")
    verify = subparsers.add_parser("verify", help="Verify a backup's files and SQLite integrity.")
    verify.add_argument("--backup-id", required=True)

    restore = subparsers.add_parser("restore", help="Restore a backup (stop the backend first).")
    restore.add_argument("--backup-id", required=True)
    restore.add_argument("--components", default="incidents,zones")
    restore.add_argument("--yes", action="store_true", help="Required confirmation for destructive restore.")

    args = parser.parse_args()
    try:
        if args.command == "create":
            result = create_backup(
                components=[item.strip() for item in args.components.split(",") if item.strip()],
                reason=args.reason,
            )
        elif args.command == "list":
            result = list_backups()
        elif args.command == "verify":
            result = verify_backup(args.backup_id)
        else:
            result = restore_backup(
                args.backup_id,
                components=[item.strip() for item in args.components.split(",") if item.strip()],
                confirm=args.yes,
            )
    except (BackupError, IncidentError) as exc:
        payload = {"error": getattr(exc, "code", "BACKUP_ERROR"), "message": str(exc)}
        print(json.dumps(payload, indent=2), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
