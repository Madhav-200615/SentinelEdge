"""Phase B5 incident management & audit trail tests.

Isolation guarantees:
  * An isolated temporary ChromaDB dir AND a temporary default incidents DB path
    are set before importing the app, so the project ChromaDB, the user cache,
    and any canonical artifact are never touched.
  * Every test then rebinds the incident store to a fresh per-test SQLite file
    under ``tmp_path`` via the ``isolated`` fixture, so tests never share state.
  * INCIDENT_MAX_SYNC is capped small so syncs stay fast; no canonical file is
    modified (the RE-003 risk-events artifact is read-only input).
"""

import os
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

_ISOLATION_DIR = tempfile.mkdtemp(prefix="ai_sentinel_incidents_")
os.environ.setdefault("AI_SENTINEL_CHROMA_DIR", os.path.join(_ISOLATION_DIR, "chroma"))
# Default DB path used by the app's module-level store; must never be created
# merely by importing the app (no automatic startup ingestion). The filename is
# kept identical to the real default so the placement contract is still covered.
_DEFAULT_DB = os.path.join(_ISOLATION_DIR, "incidents", "incidents.sqlite3")
os.environ["AI_SENTINEL_INCIDENTS_DB"] = _DEFAULT_DB

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import config  # noqa: E402
from app.main import app  # noqa: E402
from app.services import incident_service, incident_store  # noqa: E402
from app.services.incident_store import IncidentError, IncidentStore  # noqa: E402

client = TestClient(app)

ID_RE = __import__("re").compile(r"^INC-[0-9A-F]{12}$")


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """Fresh store per test + a small sync cap. Redirects global store bindings."""
    fresh = IncidentStore(tmp_path / "incidents" / "incidents.sqlite3")
    monkeypatch.setattr(incident_store, "store", fresh)
    monkeypatch.setattr(incident_service, "store", fresh)
    monkeypatch.setattr(incident_service, "INCIDENT_MAX_SYNC", 25)
    yield fresh


def do_sync(st, **kwargs):
    return incident_service.sync(st=st, **kwargs)


def seed(st):
    """Sync and return the first incident id."""
    do_sync(st)
    listing = incident_service.list_incidents(limit=1, st=st)
    assert listing["count"] >= 1
    return listing["incidents"][0]["incident_id"]


# ===========================================================================
# Storage, schema & placement
# ===========================================================================

def test_default_db_location_is_outside_project():
    project_root = Path(str(config.PROJECT_ROOT)).resolve()
    db_path = Path(str(config.INCIDENTS_DB)).resolve()
    assert project_root not in db_path.parents
    assert "6_RESULTS" not in db_path.parts
    assert db_path.name == "incidents.sqlite3"


def test_no_db_created_on_import_and_no_auto_ingestion():
    # Importing the application must not create or populate the incidents DB.
    assert not Path(_DEFAULT_DB).exists()


def test_schema_tables_and_no_video_linkage(isolated):
    seed(isolated)
    with sqlite3.connect(str(isolated.db_path)) as conn:
        tables = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        assert {"incidents", "incident_audit"} <= tables
        cols = {r[1] for r in conn.execute("PRAGMA table_info(incidents)")}
    # B4/B3 linkage is intentionally absent (decision #6: no automatic linkage).
    assert "video_job_id" not in cols
    assert "report_id" not in cols


def test_sync_creates_rows_with_valid_ids(isolated):
    res = do_sync(isolated)
    assert res["scanned"] > 0
    assert res["inserted"] == min(res["eligible"], 25)
    assert res["inserted"] > 0
    listing = incident_service.list_incidents(limit=50, st=isolated)
    assert listing["total"] == res["inserted"]
    for inc in listing["incidents"]:
        assert ID_RE.match(inc["incident_id"])
        assert inc["status"] == "new"
        assert inc["source"]["run"] == "RE-003"
        assert inc["source_sha256"]
        assert incident_service.audit(inc["incident_id"], st=isolated)["total"] >= 1


def test_sync_stats(isolated):
    do_sync(isolated)
    s = incident_service.stats(st=isolated)
    assert s["total"] > 0
    assert s["by_status"].get("new", 0) == s["total"]


# ===========================================================================
# Stable ids & normalization
# ===========================================================================

def test_incident_id_is_deterministic_and_formatted():
    a = incident_service.incident_id_for("RE-003", 717, 173)
    b = incident_service.incident_id_for("RE-003", 717, 173)
    c = incident_service.incident_id_for("RE-003", 717, 174)
    assert a == b
    assert a != c
    assert ID_RE.match(a)
    assert a == "INC-" + __import__("hashlib").sha256(
        "RE-003:717:173".encode()).hexdigest()[:12].upper()


def test_eligibility_rule_score_or_evidence():
    # score > 0 -> eligible
    assert incident_service._eligible({"risk_score": 10, "evidence": []}, None)
    # score == 0 but evidence present -> eligible
    assert incident_service._eligible({"risk_score": 0, "evidence": [{"x": 1}]}, None)
    # score == 0 and no evidence -> not eligible
    assert not incident_service._eligible({"risk_score": 0, "evidence": []}, None)
    assert not incident_service._eligible({}, None)
    # min level floor
    assert not incident_service._eligible(
        {"risk_score": 10, "risk_level": "LOW", "evidence": []}, 2)
    assert incident_service._eligible(
        {"risk_score": 10, "risk_level": "CRITICAL", "evidence": []}, 2)


# ===========================================================================
# Idempotent synchronization
# ===========================================================================

def test_resync_is_idempotent(isolated):
    first = do_sync(isolated)
    second = do_sync(isolated)
    assert second["inserted"] == 0
    assert second["existing"] == first["inserted"]
    assert incident_service.stats(st=isolated)["total"] == first["inserted"]
    # exactly one INGESTED audit row per incident
    listing = incident_service.list_incidents(limit=50, st=isolated)
    for inc in listing["incidents"]:
        assert incident_service.audit(inc["incident_id"], st=isolated)["total"] == 1


def test_resync_does_not_rewrite_supervisor_state(isolated):
    iid = seed(isolated)
    incident_service.acknowledge(iid, actor_id="sup-1", st=isolated)
    before = incident_service.get(iid, st=isolated)
    do_sync(isolated)  # resynchronize
    after = incident_service.get(iid, st=isolated)
    assert after["status"] == "acknowledged"
    assert after["created_at"] == before["created_at"]
    assert after["acknowledged_at"] == before["acknowledged_at"]
    assert after["risk"]["score"] == before["risk"]["score"]


# ===========================================================================
# Lifecycle & audit
# ===========================================================================

def test_full_lifecycle_audit_chain(isolated):
    iid = seed(isolated)
    assert incident_service.acknowledge(iid, actor_id="sup-1", st=isolated)["status"] == "acknowledged"
    assert incident_service.investigate(iid, actor_id="sup-1", st=isolated)["status"] == "investigating"
    resolved = incident_service.resolve(iid, reason="PPE reinstated", actor_id="sup-1", st=isolated)
    assert resolved["status"] == "resolved"
    assert resolved["resolution_reason"] == "PPE reinstated"
    reopened = incident_service.reopen(iid, reason="false positive recheck", actor_id="sup-1", st=isolated)
    assert reopened["status"] == "investigating"
    dismissed = incident_service.dismiss(iid, reason="duplicate", actor_id="sup-1", st=isolated)
    assert dismissed["status"] == "dismissed"

    audit = incident_service.audit(iid, st=isolated)["entries"]
    actions = [e["action"] for e in audit]
    assert actions == ["INGESTED", "ACKNOWLEDGED", "STATUS_CHANGED", "RESOLVED",
                       "REOPENED", "DISMISSED"]
    # append-only: created_at non-decreasing
    assert [e["created_at"] for e in audit] == sorted(e["created_at"] for e in audit)


def test_actor_attribution_is_unverified(isolated):
    iid = seed(isolated)
    incident_service.acknowledge(iid, actor_id="alice", st=isolated)
    entries = incident_service.audit(iid, st=isolated)["entries"]
    supervisor = [e for e in entries if e["action"] == "ACKNOWLEDGED"][0]
    assert supervisor["actor"]["id"] == "alice"
    assert supervisor["actor"]["attribution"] == "unverified"
    ingest = [e for e in entries if e["action"] == "INGESTED"][0]
    assert ingest["actor"]["type"] == "system"
    assert ingest["actor"]["attribution"] == "system"


def test_repeated_acknowledge_is_noop(isolated):
    iid = seed(isolated)
    incident_service.acknowledge(iid, actor_id="a", st=isolated)
    second = incident_service.acknowledge(iid, actor_id="a", st=isolated)
    assert second["changed"] is False
    assert second["status"] == "acknowledged"
    assert second["audit_count"] == 2  # INGESTED + one ACKNOWLEDGED


def test_invalid_transitions_and_required_reason(isolated):
    iid = seed(isolated)
    # resolve straight from 'new' is invalid
    with pytest.raises(IncidentError) as e1:
        incident_service.resolve(iid, reason="x", st=isolated)
    assert e1.value.status_code == 409
    # resolve requires a reason
    incident_service.acknowledge(iid, st=isolated)
    with pytest.raises(IncidentError) as e2:
        incident_service.resolve(iid, reason="  ", st=isolated)
    assert e2.value.status_code == 422
    assert e2.value.code in ("MISSING_FIELD", "MISSING_REASON")
    # reopening a non-closed incident is invalid
    with pytest.raises(IncidentError) as e3:
        incident_service.reopen(iid, reason="x", st=isolated)
    assert e3.value.status_code == 409


def test_unknown_and_malformed_ids(isolated):
    seed(isolated)
    with pytest.raises(IncidentError) as e:
        incident_service.get("INC-000000000000", st=isolated)
    assert e.value.status_code == 404
    for bad in ("not-an-id", "INC-xyz", "inc-88fd82327462"):
        with pytest.raises(IncidentError) as e:
            incident_service.get(bad, st=isolated)
        assert e.value.status_code == 404


# ===========================================================================
# Audit integrity (append-only)
# ===========================================================================

def test_audit_table_rejects_update_and_delete(isolated):
    seed(isolated)
    with sqlite3.connect(str(isolated.db_path)) as conn:
        audit_id = conn.execute("SELECT audit_id FROM incident_audit LIMIT 1").fetchone()[0]
        with pytest.raises(sqlite3.Error):
            conn.execute("UPDATE incident_audit SET note='tampered' WHERE audit_id=?", (audit_id,))
        with pytest.raises(sqlite3.Error):
            conn.execute("DELETE FROM incident_audit WHERE audit_id=?", (audit_id,))


# ===========================================================================
# Transactions, failure & recovery
# ===========================================================================

def test_failed_transition_rolls_back_atomically(isolated, monkeypatch):
    iid = seed(isolated)
    before = incident_service.get(iid, st=isolated)

    def boom(*a, **k):
        raise RuntimeError("audit insert exploded")

    monkeypatch.setattr(isolated, "_append_audit", boom)
    with pytest.raises(RuntimeError):
        incident_service.acknowledge(iid, st=isolated)

    after = incident_service.get(iid, st=isolated)
    assert after["status"] == "new"
    assert after["updated_at"] == before["updated_at"]
    assert after["audit_count"] == before["audit_count"]


def test_missing_source_preserves_existing(isolated, monkeypatch):
    iid = seed(isolated)
    monkeypatch.setattr(incident_service, "RISK_EVENTS_FILE", "/nonexistent/risk_events.json")
    with pytest.raises(IncidentError) as e:
        do_sync(isolated)
    assert e.value.status_code == 503
    assert e.value.code == "SOURCE_UNAVAILABLE"
    # stored incidents are untouched
    assert incident_service.get(iid, st=isolated) is not None


def test_corrupt_db_is_not_replaced(tmp_path):
    db = tmp_path / "incidents" / "incidents.sqlite3"
    db.parent.mkdir(parents=True, exist_ok=True)
    garbage = b"this is definitely not a sqlite database" * 4
    db.write_bytes(garbage)

    st = IncidentStore(db)
    with pytest.raises(IncidentError) as e:
        st.stats()
    assert e.value.status_code == 500
    assert e.value.code == "DB_UNAVAILABLE"
    # original bytes preserved; never deleted or recreated empty
    assert db.exists()
    assert db.read_bytes() == garbage


def test_newer_schema_is_refused(tmp_path):
    db = tmp_path / "incidents" / "incidents.sqlite3"
    st = IncidentStore(db)
    st.ensure_schema()
    with sqlite3.connect(str(db)) as conn:
        conn.execute("PRAGMA user_version=999")
    st2 = IncidentStore(db)
    with pytest.raises(IncidentError) as e:
        st2.stats()
    assert e.value.status_code == 500
    assert e.value.code == "DB_SCHEMA_TOO_NEW"


def test_online_backup_is_consistent(tmp_path, isolated):
    iid = seed(isolated)
    incident_service.acknowledge(iid, actor_id="sup-1", st=isolated)

    dest = tmp_path / "backup" / "incidents_backup.sqlite3"
    isolated.backup(dest)
    assert dest.exists()
    # the snapshot is a self-contained DB (no WAL/SHM dependency)
    assert not Path(str(dest) + "-wal").exists()

    restored = IncidentStore(dest)
    restored_inc = restored.get(iid)
    assert restored_inc is not None
    assert restored_inc["status"] == "acknowledged"
    entries, total = restored.audit(iid)
    assert total == 2  # INGESTED + ACKNOWLEDGED
    # original DB still intact and independently usable
    assert isolated.get(iid)["status"] == "acknowledged"


def test_id_collision_guard(tmp_path, monkeypatch):
    st = IncidentStore(tmp_path / "incidents" / "incidents.sqlite3")

    def rec(iid, frame):
        return {
            "incident_id": iid, "source_run": "RE-003", "source_file": "x.json",
            "frame_id": frame, "worker_id": 1, "risk_score": 50, "risk_level": "HIGH",
            "risk_reasons": [], "evidence": [], "ppe_source": None,
            "hazard_zone_inside": None, "observation": {},
            "created_at": incident_store.now_iso(), "source_sha256": "deadbeef",
        }

    # Same deterministic id, same source tuple -> idempotent.
    assert st.insert_incidents([rec("INC-AAAAAAAAAAAA", 1)])["inserted"] == 1
    assert st.insert_incidents([rec("INC-AAAAAAAAAAAA", 1)])["existing"] == 1
    # Same id, DIFFERENT source tuple -> explicit conflict, no silent drop/overwrite.
    with pytest.raises(IncidentError) as e:
        st.insert_incidents([rec("INC-AAAAAAAAAAAA", 2)])
    assert e.value.status_code == 409
    assert e.value.code == "INCIDENT_ID_COLLISION"
    assert st.get("INC-AAAAAAAAAAAA")["source"]["frame_id"] == 1


# ===========================================================================
# API routes & validation
# ===========================================================================

def test_api_source_stats_list_detail_audit(isolated):
    assert client.get("/api/incidents/source").status_code == 200

    synced = client.post("/api/incidents/sync")
    assert synced.status_code == 200
    body = synced.json()
    assert body["source_run"] == "RE-003"
    assert body["inserted"] > 0

    stats = client.get("/api/incidents/stats").json()
    assert stats["total"] == body["inserted"]

    listing = client.get("/api/incidents?limit=5").json()
    assert listing["count"] <= 5
    assert listing["total"] == body["inserted"]
    iid = listing["incidents"][0]["incident_id"]

    detail = client.get(f"/api/incidents/{iid}")
    assert detail.status_code == 200
    assert detail.json()["incident_id"] == iid

    audit = client.get(f"/api/incidents/{iid}/audit").json()
    assert audit["count"] >= 1
    assert audit["entries"][0]["action"] == "INGESTED"


def test_api_lifecycle_endpoints(isolated):
    client.post("/api/incidents/sync")
    iid = client.get("/api/incidents?limit=1").json()["incidents"][0]["incident_id"]

    assert client.post(f"/api/incidents/{iid}/acknowledge",
                       json={"actor_id": "sup"}).json()["status"] == "acknowledged"
    assert client.post(f"/api/incidents/{iid}/status",
                       json={"status": "investigating"}).json()["status"] == "investigating"
    assert client.post(f"/api/incidents/{iid}/resolve",
                       json={"reason": "fixed"}).json()["status"] == "resolved"
    assert client.post(f"/api/incidents/{iid}/reopen",
                       json={"reason": "recheck"}).json()["status"] == "investigating"
    assert client.post(f"/api/incidents/{iid}/dismiss",
                       json={"reason": "dup"}).json()["status"] == "dismissed"
    assert client.post(f"/api/incidents/{iid}/notes",
                       json={"note": "closing note"}).json()["status"] == "dismissed"


def test_api_validation_errors(isolated):
    client.post("/api/incidents/sync")
    assert client.get("/api/incidents?status=bogus").status_code == 422
    assert client.get("/api/incidents?risk_level=BOGUS").status_code == 422
    assert client.get("/api/incidents?limit=9999").status_code == 422
    assert client.get("/api/incidents/INC-000000000000").status_code == 404
    assert client.get("/api/incidents/not-an-id").status_code == 404
    iid = client.get("/api/incidents?limit=1").json()["incidents"][0]["incident_id"]
    assert client.post(f"/api/incidents/{iid}/status", json={"status": "nope"}).status_code == 422
    assert client.post(f"/api/incidents/{iid}/resolve", json={}).status_code == 422


def test_api_does_not_disturb_existing_endpoints(isolated):
    # B3 video sources, B4 reports, RAG status, and health must remain intact.
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/video/sources").status_code == 200
    assert client.get("/api/rag/status").status_code == 200
    assert client.get("/api/events?limit=1").status_code == 200
