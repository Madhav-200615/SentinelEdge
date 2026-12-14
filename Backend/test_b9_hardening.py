"""Phase B9 authentication, backups, queue safety, logging, and rate-limit tests."""

from __future__ import annotations

import json
import logging

import pytest
from fastapi.testclient import TestClient

from app import auth as auth_module
from app import config
from app.logging_config import JsonFormatter, sanitize_log_text
from app.startup import ConfigError, validate_runtime_config
from app.main import app
from app.services import backup_service, rate_limit
from app.services.backup_service import BackupError
from app.services.hazard_zones import HazardZoneStore
from app.services.incident_store import IncidentStore
from app.services.rate_limit import RateLimitRule, RateLimiter
from app.services.video_jobs import (
    QueueClosedError,
    QueueFullError,
    VideoJobStore,
)

PASSWORD = "correct-horse-battery-staple"
AUTH_SECRET = "test-secret-" + "x" * 40


@pytest.fixture
def enabled_auth(monkeypatch):
    settings = auth_module.AuthSettings(
        enabled=True,
        username="supervisor",
        password_hash=auth_module.hash_password(PASSWORD),
        secret=AUTH_SECRET,
        token_ttl_seconds=3600,
        cookie_secure=False,
        cookie_samesite="lax",
    )
    manager = auth_module.AuthManager(settings)
    monkeypatch.setattr(auth_module, "auth_manager", manager)
    return manager


@pytest.fixture
def backup_env(tmp_path):
    incidents_db = tmp_path / "state" / "incidents.sqlite3"
    zones_dir = tmp_path / "state" / "zones"
    backups_dir = tmp_path / "backups"
    store = IncidentStore(incidents_db)
    store.insert_incidents([incident("INC-AAAAAAAAAAAA", 1)])
    zones = HazardZoneStore(zones_dir)
    zones.create("project", "ef-004-fused-demo", zone_payload("First zone"))
    return {
        "incidents_db": incidents_db,
        "zones_dir": zones_dir,
        "backups_dir": backups_dir,
        "store": store,
        "zones": zones,
    }


def incident(incident_id: str, frame_id: int, *, run: str = "RE-003") -> dict:
    return {
        "incident_id": incident_id,
        "source_run": run,
        "source_file": "fused_events.json",
        "frame_id": frame_id,
        "worker_id": 1,
        "risk_score": 80,
        "risk_level": "HIGH",
        "risk_reasons": ["PPE_MISSING"],
        "evidence": [],
        "ppe_source": "ppe",
        "hazard_zone_inside": False,
        "observation": {},
        "created_at": "2026-01-01T00:00:00+00:00",
        "source_sha256": "a" * 64,
    }


def zone_payload(name: str) -> dict:
    return {
        "name": name,
        "polygon": [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]],
    }


def auth_headers(manager, role: str = "supervisor", ttl: int = 3600) -> dict[str, str]:
    token = manager.issue_token(role=role, ttl_seconds=ttl)
    return {"Authorization": f"Bearer {token}"}


def test_health_is_public_but_sensitive_routes_require_auth(enabled_auth):
    client = TestClient(app)
    assert client.get("/api/health").status_code == 200
    response = client.get("/api/video/sources")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "NOT_AUTHENTICATED"
    assert response.headers["www-authenticate"] == "Bearer"
    for protected in ("/", "/docs", "/openapi.json", "/api/rag/status", "/api/admin/backups"):
        hidden = client.get(protected, follow_redirects=False)
        assert hidden.status_code == 401, protected


def test_login_bearer_cookie_me_and_logout(enabled_auth):
    client = TestClient(app)
    login = client.post("/api/auth/login", json={"username": "supervisor", "password": PASSWORD})
    assert login.status_code == 200
    body = login.json()
    assert body["token_type"] == "bearer"
    assert body["user"] == {"username": "supervisor", "role": "supervisor"}
    assert "password" not in json.dumps(body).lower()
    assert login.headers["cache-control"] == "no-store"
    assert config.AUTH_COOKIE_NAME in client.cookies

    assert client.get("/api/auth/me").json()["username"] == "supervisor"
    assert client.get("/api/video/sources").status_code == 200

    token = body["access_token"]
    bearer_client = TestClient(app)
    headers = {"Authorization": f"Bearer {token}"}
    assert bearer_client.get("/api/auth/me", headers=headers).status_code == 200
    assert bearer_client.post("/api/auth/logout", headers=headers).status_code == 200
    revoked = bearer_client.get("/api/auth/me", headers=headers)
    assert revoked.status_code == 401
    assert revoked.json()["error"]["code"] == "SESSION_REVOKED"


def test_invalid_credentials_expired_tokens_and_wrong_role(enabled_auth):
    client = TestClient(app)
    bad = client.post("/api/auth/login", json={"username": "supervisor", "password": "wrong-password"})
    assert bad.status_code == 401
    assert bad.json()["error"]["code"] == "INVALID_CREDENTIALS"

    expired = auth_headers(enabled_auth, ttl=-1)
    response = client.get("/api/video/sources", headers=expired)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "TOKEN_EXPIRED"

    forbidden = client.get("/api/video/sources", headers=auth_headers(enabled_auth, role="viewer"))
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "FORBIDDEN"

    malformed = client.get("/api/video/sources", headers={"Authorization": "Basic abc"})
    assert malformed.status_code == 401


def test_auth_401_keeps_cors_headers_for_allowed_origin(enabled_auth):
    client = TestClient(app)
    response = client.get(
        "/api/video/sources",
        headers={"Origin": "http://localhost:5173"},
    )
    assert response.status_code == 401
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert response.headers["x-request-id"]

    preflight = client.options(
        "/api/video/jobs",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert len(preflight.headers["x-request-id"]) == 32


def test_login_is_rejected_when_auth_is_explicitly_disabled(monkeypatch):
    disabled = auth_module.AuthManager(auth_module.AuthSettings(enabled=False))
    monkeypatch.setattr(auth_module, "auth_manager", disabled)
    response = TestClient(app).post(
        "/api/auth/login",
        json={"username": "supervisor", "password": PASSWORD},
    )
    assert response.status_code == 409


def test_wrong_or_missing_auth_secret_is_reported_not_guessed():
    settings = auth_module.AuthSettings(
        enabled=True,
        username="supervisor",
        password_hash="",
        secret="",
    )
    errors = " ".join(settings.validation_errors())
    assert "AUTH_PASSWORD_HASH" in errors
    assert "AUTH_SECRET" in errors


def test_rate_limiter_window_and_endpoint_429(monkeypatch):
    limiter = RateLimiter(
        enabled=True,
        rules=(RateLimitRule("POST", "/api/auth/login", 2, 60, name="login_test"),),
        default_limit=0,
    )
    assert limiter.check("POST", "/api/auth/login", "127.0.0.1", now=100.0).allowed
    assert limiter.check("POST", "/api/auth/login", "127.0.0.1", now=101.0).allowed
    denied = limiter.check("POST", "/api/auth/login", "127.0.0.1", now=102.0)
    assert not denied.allowed
    assert denied.retry_after == 58

    monkeypatch.setattr(rate_limit, "rate_limiter", limiter)
    client = TestClient(app)
    payload = {"username": "supervisor", "password": PASSWORD}
    first = client.post("/api/auth/login", json=payload)
    second = client.post("/api/auth/login", json=payload)
    third = client.post("/api/auth/login", json=payload)
    assert first.status_code != 429
    assert second.status_code != 429
    assert third.status_code == 429
    assert 58 <= int(third.headers["retry-after"]) <= 60


def test_request_id_echo_validation_and_redaction():
    client = TestClient(app)
    supplied = client.get("/api/health", headers={"X-Request-ID": "trace-123.abc"})
    assert supplied.headers["x-request-id"] == "trace-123.abc"

    invalid = client.get("/api/health", headers={"X-Request-ID": "not valid!"})
    assert invalid.headers["x-request-id"] != "not valid!"
    assert len(invalid.headers["x-request-id"]) == 32

    record = logging.LogRecord("test", logging.INFO, __file__, 1, "login", (), None)
    record.request_id = "trace-log"
    record.event = "login"
    payload = json.loads(JsonFormatter().format(record))
    assert payload["request_id"] == "trace-log"
    assert payload["event"] == "login"

    sensitive = (
        "Authorization: Bearer super-secret-token password=hunter2 "
        "/Users/admin/private/state.json"
    )
    sanitized = sanitize_log_text(sensitive)
    assert "super-secret-token" not in sanitized
    assert "hunter2" not in sanitized
    assert "/Users/admin" not in sanitized


def test_backup_create_verify_manifest_and_runtime_validation(backup_env):
    result = backup_service.create_backup(
        components=["incidents", "zones"],
        reason="test",
        backups_dir=backup_env["backups_dir"],
        incidents_db=backup_env["incidents_db"],
        zones_dir=backup_env["zones_dir"],
    )
    assert result["components"]["incidents"]["file_count"] == 1
    assert result["components"]["zones"]["file_count"] == 1

    verified = backup_service.verify_backup(
        result["backup_id"],
        backups_dir=backup_env["backups_dir"],
    )
    assert verified["verified"] is True
    assert verified["file_count"] == 2

    backups = backup_service.list_backups(backups_dir=backup_env["backups_dir"])
    assert backups[0]["backup_id"] == result["backup_id"]
    validate_runtime_config()


def test_startup_rejects_runtime_paths_inside_project(monkeypatch):
    monkeypatch.setattr(config, "JOBS_DIR", config.PROJECT_ROOT / "unsafe_jobs")
    with pytest.raises(ConfigError) as exc:
        validate_runtime_config()
    assert "AI_SENTINEL_JOBS_DIR" in str(exc.value)


def test_backup_tampering_and_path_traversal_are_rejected(backup_env, tmp_path):
    result = backup_service.create_backup(
        components=["incidents", "zones"],
        backups_dir=backup_env["backups_dir"],
        incidents_db=backup_env["incidents_db"],
        zones_dir=backup_env["zones_dir"],
    )
    zone_file = next((backup_env["backups_dir"] / result["backup_id"] / "zones").rglob("zones.json"))
    zone_file.write_text("{}", encoding="utf-8")
    with pytest.raises(BackupError) as tampered:
        backup_service.verify_backup(result["backup_id"], backups_dir=backup_env["backups_dir"])
    assert tampered.value.code == "BACKUP_TAMPERED"

    fake_id = "backup-20260101T000000Z-deadbeef"
    fake = backup_env["backups_dir"] / fake_id
    fake.mkdir()
    (fake / "manifest.json").write_text(
        json.dumps(
            {
                "manifest_version": 1,
                "backup_id": fake_id,
                "created_at": "2026-01-01T00:00:00+00:00",
                "app_version": "1.5.0",
                "reason": "fake",
                "components": {},
                "files": [
                    {
                        "path": "../../outside.json",
                        "sha256": "0" * 64,
                        "size": 0,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(BackupError) as traversal:
        backup_service.verify_backup(fake_id, backups_dir=backup_env["backups_dir"])
    assert traversal.value.code == "BACKUP_MANIFEST_INVALID"
    assert not (tmp_path / "outside.json").exists()


def test_backup_never_overwrites_existing_id(backup_env, monkeypatch):
    monkeypatch.setattr(backup_service, "_backup_id", lambda: "backup-20260101T000000Z-deadbeef")
    backup_service.create_backup(
        components=["incidents"],
        backups_dir=backup_env["backups_dir"],
        incidents_db=backup_env["incidents_db"],
        zones_dir=backup_env["zones_dir"],
    )
    with pytest.raises(BackupError) as duplicate:
        backup_service.create_backup(
            components=["incidents"],
            backups_dir=backup_env["backups_dir"],
            incidents_db=backup_env["incidents_db"],
            zones_dir=backup_env["zones_dir"],
        )
    assert duplicate.value.code == "BACKUP_EXISTS"


def test_restore_creates_pre_restore_backup_and_replaces_state(backup_env):
    result = backup_service.create_backup(
        components=["incidents", "zones"],
        backups_dir=backup_env["backups_dir"],
        incidents_db=backup_env["incidents_db"],
        zones_dir=backup_env["zones_dir"],
    )

    backup_env["store"].insert_incidents([incident("INC-BBBBBBBBBBBB", 2)])
    backup_env["zones"].create("project", "ef-004-fused-demo", zone_payload("Second zone"))
    assert backup_env["store"].stats()["total"] == 2
    assert len(backup_env["zones"].list_zones("project", "ef-004-fused-demo")) == 2

    restored = backup_service.restore_backup(
        result["backup_id"],
        components=["incidents", "zones"],
        confirm=True,
        backups_dir=backup_env["backups_dir"],
        incidents_db=backup_env["incidents_db"],
        zones_dir=backup_env["zones_dir"],
    )
    assert restored["restored"] is True
    assert restored["components"] == {"incidents": 1, "zones": 1}
    assert backup_env["store"].get("INC-AAAAAAAAAAAA") is not None
    assert backup_env["store"].get("INC-BBBBBBBBBBBB") is None
    assert [zone["name"] for zone in backup_env["zones"].list_zones("project", "ef-004-fused-demo")] == [
        "First zone"
    ]

    pre_id = restored["pre_restore_backup_id"]
    verified = backup_service.verify_backup(pre_id, backups_dir=backup_env["backups_dir"])
    assert verified["components"]["incidents"]["file_count"] == 1
    assert backup_env["store"].stats()["total"] == 1


def test_restore_requires_confirmation(backup_env):
    result = backup_service.create_backup(
        components=["incidents"],
        backups_dir=backup_env["backups_dir"],
        incidents_db=backup_env["incidents_db"],
        zones_dir=backup_env["zones_dir"],
    )
    with pytest.raises(BackupError) as exc:
        backup_service.restore_backup(
            result["backup_id"],
            confirm=False,
            backups_dir=backup_env["backups_dir"],
            incidents_db=backup_env["incidents_db"],
            zones_dir=backup_env["zones_dir"],
        )
    assert exc.value.code == "CONFIRMATION_REQUIRED"


def test_admin_backup_routes_are_authenticated_and_do_not_expose_paths(enabled_auth):
    client = TestClient(app)
    assert client.get("/api/admin/backups").status_code == 401
    response = client.get("/api/admin/backups", headers=auth_headers(enabled_auth))
    assert response.status_code == 200
    body = response.json()
    assert "backups" in body
    assert "/Users/" not in json.dumps(body)


def isolated_queue_store(tmp_path, *, max_queue_size: int = 2, timeout: float = 0.5) -> VideoJobStore:
    store = VideoJobStore(tmp_path / "jobs", max_queue_size=max_queue_size, shutdown_timeout=timeout)
    store._ensure_worker = lambda: None  # type: ignore[method-assign]
    return store


def create_queue_job(store: VideoJobStore, *, enqueue: bool = True) -> dict:
    return store.create(
        source={"type": "project", "video_id": "ef-004-fused-demo", "filename": "x.mp4"},
        params={"frame_stride": 1, "max_frames": 1, "conf": 0.25},
        enqueue=enqueue,
    )


def test_queue_capacity_overload_and_idempotent_enqueue(tmp_path):
    store = isolated_queue_store(tmp_path, max_queue_size=1)
    first = create_queue_job(store)
    assert store.queue_status()["queued"] == 1
    assert store.has_capacity() is False
    with pytest.raises(QueueFullError):
        create_queue_job(store)

    store.enqueue(first["job_id"])
    assert store.queue_status()["queued"] == 1


def test_cancelling_queued_job_frees_capacity_and_terminal_enqueue_is_noop(tmp_path):
    store = isolated_queue_store(tmp_path, max_queue_size=1)
    first = create_queue_job(store)
    cancelled = store.cancel(first["job_id"])
    assert cancelled["status"] == "cancelled"
    assert store.has_capacity() is True
    store.enqueue(first["job_id"])
    assert store.queue_status()["queued"] == 0
    second = create_queue_job(store)
    assert store.queue_status()["queued"] == 1
    store.cancel(second["job_id"])


def test_shutdown_interrupts_queue_and_rejects_new_work(tmp_path):
    store = isolated_queue_store(tmp_path, max_queue_size=5)
    first = create_queue_job(store)
    second = create_queue_job(store)
    store.update(first["job_id"], status="running")

    summary = store.shutdown()
    assert summary["interrupted_queued"] == 1
    assert summary["cancel_requested_running"] == 1
    assert summary["worker_stopped"] is True
    assert store.get(first["job_id"])["status"] == "running"
    assert store.is_cancelled(first["job_id"]) is True
    queued = store.get(second["job_id"])
    assert queued["status"] == "interrupted"
    assert queued["error"]["error"] == "SHUTDOWN"
    assert store.job_dir(first["job_id"]).exists()
    assert store.job_dir(second["job_id"]).exists()

    with pytest.raises(QueueClosedError):
        create_queue_job(store)
    store.enqueue(first["job_id"])
    assert store.queue_status()["queued"] == 0


def test_restart_recovers_queued_and_running_as_interrupted(tmp_path):
    jobs_dir = tmp_path / "jobs"
    store = VideoJobStore(jobs_dir, max_queue_size=5)
    store._ensure_worker = lambda: None  # type: ignore[method-assign]
    queued = create_queue_job(store)
    running = create_queue_job(store)
    store.update(running["job_id"], status="running", started_at="2026-01-01T00:00:00+00:00")

    restarted = VideoJobStore(jobs_dir, max_queue_size=5)
    assert restarted.get(queued["job_id"])["status"] == "interrupted"
    assert restarted.get(running["job_id"])["status"] == "interrupted"
    persisted = json.loads((jobs_dir / running["job_id"] / "metadata.json").read_text(encoding="utf-8"))
    assert persisted["status"] == "interrupted"
    assert persisted["error"]["error"] == "INTERRUPTED"


def test_video_route_returns_503_when_queue_is_full(monkeypatch):
    from app.services import video_jobs

    monkeypatch.setattr(video_jobs.store, "has_capacity", lambda: False)
    response = TestClient(app).post(
        "/api/video/jobs/from-project",
        json={"video_id": "ef-004-fused-demo"},
    )
    assert response.status_code == 503
    assert response.headers["retry-after"] == "5"


def test_readiness_public_and_reports_safe_status(monkeypatch):
    disabled = auth_module.AuthManager(auth_module.AuthSettings(enabled=False))
    monkeypatch.setattr(auth_module, "auth_manager", disabled)
    response = TestClient(app).get("/api/ready")
    assert response.status_code in {200, 503}
    body = response.json()
    assert body["auth_required"] is False
    assert "checks" in body
