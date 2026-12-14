"""Persistent incident store + append-only audit trail (Phase B5).

Design:
  * SQLite via the Python standard library (`sqlite3`) — no new dependency.
  * The database lives OUTSIDE the project tree by default
    (``~/.cache/AI-SENTINEL/incidents/incidents.sqlite3``), overridable with
    ``AI_SENTINEL_INCIDENTS_DB``. It is never stored under the project or
    ``6_RESULTS``.
  * WAL journaling + ``busy_timeout`` + ``BEGIN IMMEDIATE`` write transactions
    give safe concurrent reads and serialized writers.
  * The audit trail is append-only: triggers reject UPDATE/DELETE, and rows are
    only ever inserted inside the same transaction as the mutation they record.

Honesty / safety:
  * No fabricated data. Only canonical observations or explicit supervisor
    actions are recorded; timestamps are server UTC.
  * Recovery is non-destructive: a missing DB is created; a corrupt/unreadable
    DB raises an error and is never deleted, quarantined, or recreated.
"""

from __future__ import annotations

import json
import re
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from app.config import INCIDENTS_DB

SCHEMA_VERSION = 1
INCIDENT_ID_RE = re.compile(r"^INC-[0-9A-F]{12}$")
VALID_STATUSES = ("new", "acknowledged", "investigating", "resolved", "dismissed")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS incidents (
    incident_id        TEXT PRIMARY KEY,
    source_run         TEXT NOT NULL,
    source_file        TEXT NOT NULL,
    frame_id           INTEGER NOT NULL,
    worker_id          INTEGER NOT NULL,
    risk_score         INTEGER,
    risk_level         TEXT,
    risk_reasons       TEXT NOT NULL DEFAULT '[]',
    evidence           TEXT NOT NULL DEFAULT '[]',
    ppe_source         TEXT,
    hazard_zone_inside INTEGER,
    observation        TEXT NOT NULL DEFAULT '{}',
    status             TEXT NOT NULL DEFAULT 'new',
    created_at         TEXT NOT NULL,
    updated_at         TEXT NOT NULL,
    acknowledged_at    TEXT,
    investigated_at    TEXT,
    closed_at          TEXT,
    resolution_reason  TEXT,
    source_sha256      TEXT,
    UNIQUE(source_run, frame_id, worker_id)
);

CREATE TABLE IF NOT EXISTS incident_audit (
    audit_id    TEXT PRIMARY KEY,
    incident_id TEXT NOT NULL REFERENCES incidents(incident_id),
    action      TEXT NOT NULL,
    prev_status TEXT,
    new_status  TEXT,
    note        TEXT,
    reason      TEXT,
    actor_type  TEXT NOT NULL,
    actor_id    TEXT,
    attribution TEXT NOT NULL,
    created_at  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_incidents_status     ON incidents(status);
CREATE INDEX IF NOT EXISTS idx_incidents_risk_level ON incidents(risk_level);
CREATE INDEX IF NOT EXISTS idx_incidents_worker     ON incidents(worker_id);
CREATE INDEX IF NOT EXISTS idx_incidents_created    ON incidents(created_at);
CREATE INDEX IF NOT EXISTS idx_audit_incident       ON incident_audit(incident_id);
CREATE INDEX IF NOT EXISTS idx_audit_created        ON incident_audit(created_at);

CREATE TRIGGER IF NOT EXISTS incident_audit_no_update
BEFORE UPDATE ON incident_audit
BEGIN
    SELECT RAISE(ABORT, 'incident_audit is append-only');
END;

CREATE TRIGGER IF NOT EXISTS incident_audit_no_delete
BEFORE DELETE ON incident_audit
BEGIN
    SELECT RAISE(ABORT, 'incident_audit is append-only');
END;
"""


class IncidentError(Exception):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class IncidentStore:
    def __init__(self, db_path: Path = INCIDENTS_DB):
        self.db_path = Path(db_path)
        self._schema_lock = threading.RLock()
        self._schema_ready = False

    # ------------------------------------------------------------- schema
    def ensure_schema(self) -> None:
        if self._schema_ready:
            return
        with self._schema_lock:
            if self._schema_ready:
                return
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            try:
                conn = sqlite3.connect(str(self.db_path), timeout=5.0, isolation_level=None)
            except sqlite3.Error as exc:
                raise IncidentError(500, "DB_UNAVAILABLE", f"Could not open incident database: {exc}")
            try:
                conn.execute("PRAGMA journal_mode=WAL")
                conn.execute("PRAGMA foreign_keys=ON")
                version = int(conn.execute("PRAGMA user_version").fetchone()[0])
                if version > SCHEMA_VERSION:
                    raise IncidentError(
                        500, "DB_SCHEMA_TOO_NEW",
                        f"Incident database schema version {version} is newer than supported "
                        f"{SCHEMA_VERSION}; refusing to modify it.",
                    )
                conn.executescript(_SCHEMA)
                if version == 0:
                    conn.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
            except IncidentError:
                raise
            except sqlite3.DatabaseError as exc:
                raise IncidentError(500, "DB_UNAVAILABLE", f"Incident database is unreadable: {exc}")
            finally:
                conn.close()
            self._schema_ready = True

    # --------------------------------------------------------------- conn
    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=5.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=5000")
        return conn

    @contextmanager
    def _read(self):
        self.ensure_schema()
        conn = self._connect()
        try:
            yield conn
        finally:
            conn.close()

    @contextmanager
    def _write(self):
        self.ensure_schema()
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
                conn.execute("COMMIT")
            except BaseException:
                conn.execute("ROLLBACK")
                raise
        finally:
            conn.close()

    # ---------------------------------------------------------- serialize
    @staticmethod
    def _row_to_incident(row: sqlite3.Row, audit_count: Optional[int] = None) -> dict:
        return {
            "incident_id": row["incident_id"],
            "status": row["status"],
            "source": {
                "run": row["source_run"],
                "file": row["source_file"],
                "frame_id": row["frame_id"],
                "worker_id": row["worker_id"],
            },
            "risk": {
                "score": row["risk_score"],
                "level": row["risk_level"],
                "reasons": json.loads(row["risk_reasons"] or "[]"),
                "evidence": json.loads(row["evidence"] or "[]"),
                "ppe_source": row["ppe_source"],
                "hazard_zone_inside": (None if row["hazard_zone_inside"] is None
                                       else bool(row["hazard_zone_inside"])),
            },
            "observation": json.loads(row["observation"] or "{}"),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "acknowledged_at": row["acknowledged_at"],
            "investigated_at": row["investigated_at"],
            "closed_at": row["closed_at"],
            "resolution_reason": row["resolution_reason"],
            "source_sha256": row["source_sha256"],
            "audit_count": audit_count,
        }

    @staticmethod
    def _row_to_audit(row: sqlite3.Row) -> dict:
        return {
            "audit_id": row["audit_id"],
            "incident_id": row["incident_id"],
            "action": row["action"],
            "prev_status": row["prev_status"],
            "new_status": row["new_status"],
            "note": row["note"],
            "reason": row["reason"],
            "actor": {
                "type": row["actor_type"],
                "id": row["actor_id"],
                "attribution": row["attribution"],
            },
            "created_at": row["created_at"],
        }

    def _append_audit(self, conn, *, incident_id, action, prev_status, new_status,
                      note, reason, actor_type, actor_id, attribution) -> None:
        conn.execute(
            "INSERT INTO incident_audit (audit_id, incident_id, action, prev_status, new_status, "
            "note, reason, actor_type, actor_id, attribution, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            ("AUD-" + uuid.uuid4().hex[:12].upper(), incident_id, action, prev_status,
             new_status, note, reason, actor_type, actor_id, attribution, now_iso()),
        )

    def _audit_count(self, conn, incident_id: str) -> int:
        return int(conn.execute(
            "SELECT COUNT(*) FROM incident_audit WHERE incident_id=?", (incident_id,)
        ).fetchone()[0])

    # -------------------------------------------------------------- ingest
    def insert_incidents(self, records: list[dict]) -> dict:
        """Idempotently insert normalized records. Existing rows are untouched."""
        inserted = 0
        existing = 0
        with self._write() as conn:
            for rec in records:
                # Deterministic-ID collision guard: the 12-hex id is derived
                # from (source_run, frame_id, worker_id). If it already maps to
                # a *different* source tuple, a hash collision has occurred. We
                # must never silently drop the new record nor overwrite the
                # existing one, so surface it as an explicit conflict.
                prior = conn.execute(
                    "SELECT source_run, frame_id, worker_id FROM incidents WHERE incident_id=?",
                    (rec["incident_id"],),
                ).fetchone()
                if prior is not None and (
                    prior["source_run"] != rec["source_run"]
                    or prior["frame_id"] != rec["frame_id"]
                    or prior["worker_id"] != rec["worker_id"]
                ):
                    raise IncidentError(
                        409, "INCIDENT_ID_COLLISION",
                        f"Incident id {rec['incident_id']} already maps to "
                        f"{prior['source_run']}:{prior['frame_id']}:{prior['worker_id']}, "
                        "which differs from the record being ingested.",
                    )
                cur = conn.execute(
                    "INSERT OR IGNORE INTO incidents "
                    "(incident_id, source_run, source_file, frame_id, worker_id, risk_score, "
                    " risk_level, risk_reasons, evidence, ppe_source, hazard_zone_inside, "
                    " observation, status, created_at, updated_at, source_sha256) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        rec["incident_id"], rec["source_run"], rec["source_file"],
                        rec["frame_id"], rec["worker_id"], rec["risk_score"],
                        rec["risk_level"], json.dumps(rec["risk_reasons"]),
                        json.dumps(rec["evidence"]), rec["ppe_source"],
                        rec["hazard_zone_inside"], json.dumps(rec["observation"]),
                        "new", rec["created_at"], rec["created_at"], rec["source_sha256"],
                    ),
                )
                if cur.rowcount == 1:
                    inserted += 1
                    self._append_audit(
                        conn, incident_id=rec["incident_id"], action="INGESTED",
                        prev_status=None, new_status="new", note=None, reason=None,
                        actor_type="system", actor_id=None, attribution="system",
                    )
                else:
                    existing += 1
        return {"inserted": inserted, "existing": existing}

    # ------------------------------------------------------------------ get
    def get(self, incident_id: str) -> Optional[dict]:
        if not INCIDENT_ID_RE.match(incident_id or ""):
            return None
        with self._read() as conn:
            row = conn.execute("SELECT * FROM incidents WHERE incident_id=?", (incident_id,)).fetchone()
            if row is None:
                return None
            return self._row_to_incident(row, self._audit_count(conn, incident_id))

    def list(self, *, status=None, risk_level=None, worker_id=None, source_run=None,
             hazard_zone_inside=None, limit=50, offset=0, sort="created_at", order="desc") -> tuple[list[dict], int]:
        where = []
        params: list = []
        if status:
            where.append("status=?"); params.append(status)
        if risk_level:
            where.append("risk_level=?"); params.append(risk_level)
        if worker_id is not None:
            where.append("worker_id=?"); params.append(worker_id)
        if source_run:
            where.append("source_run=?"); params.append(source_run)
        if hazard_zone_inside is not None:
            where.append("hazard_zone_inside=?"); params.append(1 if hazard_zone_inside else 0)
        clause = (" WHERE " + " AND ".join(where)) if where else ""

        col = sort if sort in ("created_at", "updated_at", "risk_score", "risk_level", "worker_id") else "created_at"
        direction = "ASC" if str(order).lower() == "asc" else "DESC"

        with self._read() as conn:
            total = int(conn.execute(f"SELECT COUNT(*) FROM incidents{clause}", params).fetchone()[0])
            rows = conn.execute(
                f"SELECT * FROM incidents{clause} ORDER BY {col} {direction} LIMIT ? OFFSET ?",
                [*params, limit, offset],
            ).fetchall()
            out = [self._row_to_incident(r) for r in rows]
        return out, total

    def stats(self) -> dict:
        with self._read() as conn:
            total = int(conn.execute("SELECT COUNT(*) FROM incidents").fetchone()[0])
            by_status = {r["status"]: r["n"] for r in conn.execute(
                "SELECT status, COUNT(*) AS n FROM incidents GROUP BY status")}
            by_level = {r["risk_level"]: r["n"] for r in conn.execute(
                "SELECT risk_level, COUNT(*) AS n FROM incidents GROUP BY risk_level")}
        return {"total": total, "by_status": by_status, "by_level": by_level}

    def audit(self, incident_id: str, limit=50, offset=0) -> tuple[list[dict], int]:
        with self._read() as conn:
            total = self._audit_count(conn, incident_id)
            rows = conn.execute(
                "SELECT * FROM incident_audit WHERE incident_id=? ORDER BY created_at ASC, audit_id ASC LIMIT ? OFFSET ?",
                (incident_id, limit, offset),
            ).fetchall()
        return [self._row_to_audit(r) for r in rows], total

    # --------------------------------------------------------- transitions
    def transition(self, incident_id: str, *, target: str, action: str, allowed_from: tuple,
                   reason=None, note=None, actor_id=None, require_reason=False) -> tuple[Optional[dict], bool]:
        """Atomic status change + audit append.

        Returns (incident, changed). Repeated acknowledge/ investigating requests
        are idempotent no-ops (changed=False, no audit row).
        Raises IncidentError on unknown incident, invalid transition, or missing reason.
        """
        if not INCIDENT_ID_RE.match(incident_id or ""):
            return None, False
        with self._write() as conn:
            row = conn.execute("SELECT * FROM incidents WHERE incident_id=?", (incident_id,)).fetchone()
            if row is None:
                return None, False
            current = row["status"]

            if current == target:
                if target in ("acknowledged", "investigating"):
                    return self._row_to_incident(row, self._audit_count(conn, incident_id)), False
                raise IncidentError(409, "ALREADY_CLOSED", f"Incident is already '{current}'.")

            if current not in allowed_from:
                raise IncidentError(
                    409, "INVALID_TRANSITION",
                    f"Cannot change status from '{current}' to '{target}'.",
                )
            if require_reason and not (reason and reason.strip()):
                raise IncidentError(422, "MISSING_REASON", f"A reason is required to mark an incident as '{target}'.")

            ts = now_iso()
            acknowledged_at = row["acknowledged_at"]
            investigated_at = row["investigated_at"]
            closed_at = row["closed_at"]
            resolution_reason = row["resolution_reason"]

            if target == "acknowledged":
                acknowledged_at = acknowledged_at or ts
            if target == "investigating":
                investigated_at = ts
                closed_at = None
                resolution_reason = None
            if target in ("resolved", "dismissed"):
                closed_at = ts
                resolution_reason = reason.strip()

            conn.execute(
                "UPDATE incidents SET status=?, updated_at=?, acknowledged_at=?, investigated_at=?, "
                "closed_at=?, resolution_reason=? WHERE incident_id=?",
                (target, ts, acknowledged_at, investigated_at, closed_at, resolution_reason, incident_id),
            )
            self._append_audit(
                conn, incident_id=incident_id, action=action, prev_status=current,
                new_status=target, note=note, reason=(reason.strip() if reason and reason.strip() else None),
                actor_type="supervisor", actor_id=actor_id, attribution="unverified",
            )
            new_row = conn.execute("SELECT * FROM incidents WHERE incident_id=?", (incident_id,)).fetchone()
            return self._row_to_incident(new_row, self._audit_count(conn, incident_id)), True

    def add_note(self, incident_id: str, *, note: str, actor_id=None) -> Optional[dict]:
        if not INCIDENT_ID_RE.match(incident_id or ""):
            return None
        with self._write() as conn:
            row = conn.execute("SELECT * FROM incidents WHERE incident_id=?", (incident_id,)).fetchone()
            if row is None:
                return None
            ts = now_iso()
            conn.execute("UPDATE incidents SET updated_at=? WHERE incident_id=?", (ts, incident_id))
            self._append_audit(
                conn, incident_id=incident_id, action="NOTE_ADDED", prev_status=row["status"],
                new_status=row["status"], note=note, reason=None, actor_type="supervisor",
                actor_id=actor_id, attribution="unverified",
            )
            new_row = conn.execute("SELECT * FROM incidents WHERE incident_id=?", (incident_id,)).fetchone()
            return self._row_to_incident(new_row, self._audit_count(conn, incident_id))

    # -------------------------------------------------------------- backup
    def backup(self, dest: Path) -> Path:
        """Create a consistent snapshot using SQLite's online backup API.

        Unlike copying the raw file, this produces a self-contained database
        that does not depend on live WAL/SHM sidecars and is safe while other
        connections are active. The original database is never modified.
        """
        self.ensure_schema()
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        src = self._connect()
        try:
            dst = sqlite3.connect(str(dest))
            try:
                src.backup(dst)
            finally:
                dst.close()
        finally:
            src.close()
        return dest


store = IncidentStore()
