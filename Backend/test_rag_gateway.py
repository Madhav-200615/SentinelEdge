"""AI-SENTINEL RAG gateway hardening regression tests (Phase B2).

Verifies the hardened, additive gateway contract:
  * structured error bodies with a stable shape,
  * request-bound enforcement (limits, risk levels, session ids, ingest size),
  * capability-driven status (routes actually mounted + policy), and
  * unchanged happy-path behaviour.

ChromaDB is isolated to a temp dir before importing the app.
"""

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault(
    "AI_SENTINEL_CHROMA_DIR", tempfile.mkdtemp(prefix="ai_sentinel_gateway_chroma_")
)

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

client = TestClient(app)

ERROR_FIELDS = {"error", "message", "retryable", "component"}


def assert_rag_error(resp, status: int, error_code=None):
    assert resp.status_code == status, resp.text
    body = resp.json()
    assert isinstance(body, dict) and "detail" in body, body
    detail = body["detail"]
    assert isinstance(detail, dict), detail
    assert ERROR_FIELDS.issubset(detail), detail
    assert isinstance(detail["retryable"], bool)
    assert detail["component"] == "rag_copilot"
    assert isinstance(detail["message"], str) and detail["message"]
    if error_code is not None:
        assert detail["error"] == error_code


# --------------------------------------------------------------------------- #
# Capability-driven status / policy
# --------------------------------------------------------------------------- #

def test_status_gateway_contract_shape():
    res = client.get("/api/rag/status")
    assert res.status_code == 200
    body = res.json()
    contract = body["gateway_contract"]
    assert isinstance(contract["version"], str)
    assert "/api" in contract["base_mounts"]
    assert isinstance(contract["routes"], list) and contract["routes"]
    for route in contract["routes"]:
        assert isinstance(route["method"], str) and route["method"]
        assert route["path"].startswith("/")
    limits = contract["request_limits"]
    for key in ("ask", "incidents_search", "documents_search"):
        assert key in limits
    retry = contract["retry_policy"]
    assert retry["enabled"] is True
    assert isinstance(retry["llm_max_attempts"], int)
    assert isinstance(retry["chroma_query_max_attempts"], int)
    schema = contract["error_schema"]
    assert set(schema["fields"]) == ERROR_FIELDS


def test_capabilities_match_mounted_routes():
    body = client.get("/api/rag/status").json()
    if not body["router_mounted"]:
        return
    mounted = {r["path"] for r in body["gateway_contract"]["routes"]}
    for capability in body["capabilities"]:
        if capability == "rag/status":
            continue
        assert "/api/" + capability in mounted, capability


def test_health_components_and_retry_policy():
    res = client.get("/api/rag/health")
    assert res.status_code == 200
    body = res.json()
    components = body["components"]
    for key in ("chroma", "embeddings", "lexical", "llm"):
        assert key in components
    assert "retry_policy" in body and body["retry_policy"]["enabled"] is True


# --------------------------------------------------------------------------- #
# Structured errors — /rag/ask
# --------------------------------------------------------------------------- #

def test_ask_empty_query_structured():
    assert_rag_error(client.post("/api/rag/ask", json={"query": "   "}), 400, "EMPTY_QUERY")


def test_ask_query_too_long_structured():
    assert_rag_error(client.post("/api/rag/ask", json={"query": "x" * 5000}), 422, "QUERY_TOO_LONG")


def test_ask_top_k_bounds():
    assert_rag_error(
        client.post("/api/rag/ask", json={"query": "risk", "top_k_incidents": 0}),
        422, "INVALID_BOUNDS",
    )
    assert_rag_error(
        client.post("/api/rag/ask", json={"query": "risk", "top_k_docs": 100000}),
        422, "INVALID_BOUNDS",
    )


# --------------------------------------------------------------------------- #
# Structured errors — /rag/incidents/search
# --------------------------------------------------------------------------- #

def test_incidents_search_limit_bounds():
    assert_rag_error(client.post("/api/rag/incidents/search", json={"limit": 0}), 422, "INVALID_BOUNDS")
    assert_rag_error(client.post("/api/rag/incidents/search", json={"limit": 99999}), 422, "INVALID_BOUNDS")


def test_incidents_search_bad_risk_level():
    assert_rag_error(
        client.post("/api/rag/incidents/search", json={"risk_level": "BOGUS"}),
        422, "INVALID_RISK_LEVEL",
    )


def test_incidents_search_inconsistent_scores():
    assert_rag_error(
        client.post("/api/rag/incidents/search", json={"min_risk_score": 100, "max_risk_score": 20}),
        422, "INVALID_RISK_SCORE",
    )


def test_incidents_search_happy_path_unchanged():
    res = client.post("/api/rag/incidents/search", json={"risk_level": "HIGH", "limit": 3})
    assert res.status_code == 200
    body = res.json()
    assert body["count"] >= 1
    for inc in body["incidents"]:
        assert inc["risk_level"] == "HIGH"


# --------------------------------------------------------------------------- #
# Structured errors — /rag/documents/search
# --------------------------------------------------------------------------- #

def test_documents_search_empty_and_bounds():
    assert_rag_error(client.post("/api/rag/documents/search", json={"query": "  "}), 400, "EMPTY_QUERY")
    assert_rag_error(
        client.post("/api/rag/documents/search", json={"query": "helmet", "limit": 0}),
        422, "INVALID_BOUNDS",
    )
    assert_rag_error(
        client.post("/api/rag/documents/search", json={"query": "helmet", "limit": 100000}),
        422, "INVALID_BOUNDS",
    )


# --------------------------------------------------------------------------- #
# Structured errors — sessions / reports / ingest
# --------------------------------------------------------------------------- #

def test_session_id_too_long_and_not_found():
    assert_rag_error(client.get("/api/rag/sessions/" + "a" * 200 + "/summary"), 422, "INVALID_SESSION_ID")
    assert_rag_error(client.get("/api/rag/sessions/1/summary"), 404, "SESSION_NOT_FOUND")


def test_report_invalid_format_and_level():
    assert_rag_error(
        client.post("/api/rag/reports/generate", json={"risk_level": "HIGH", "format": "xml"}),
        422, "INVALID_FORMAT",
    )
    assert_rag_error(
        client.post("/api/rag/reports/generate", json={"risk_level": "NOPE", "format": "json"}),
        422, "INVALID_RISK_LEVEL",
    )


def test_ingest_errors():
    assert_rag_error(client.post("/api/rag/ingest", json={"doc_name": "x.txt"}), 400, "EMPTY_INGEST")
    assert_rag_error(
        client.post("/api/rag/ingest", json={"doc_path": "/etc/hosts"}),
        400, "PATH_OUTSIDE_PROJECT",
    )
    missing = str(BACKEND_DIR / "definitely_missing_doc_xyz.txt")
    assert_rag_error(client.post("/api/rag/ingest", json={"doc_path": missing}), 404, "DOCUMENT_NOT_FOUND")
    assert_rag_error(
        client.post("/api/rag/ingest", json={"doc_content": "y" * 200000}),
        422, "DOCUMENT_TOO_LARGE",
    )


def test_ingest_happy_path_idempotent():
    payload = {"doc_name": "gw_test.txt", "doc_content": "Helmets required in zone HZ-009."}
    first = client.post("/api/rag/ingest", json=payload)
    assert first.status_code == 200
    second = client.post("/api/rag/ingest", json=payload)
    assert second.status_code == 200
    assert second.json()["deduplicated"] is True


# --------------------------------------------------------------------------- #
# Happy-path still intact
# --------------------------------------------------------------------------- #

def test_ask_retrieval_only_still_works(monkeypatch):
    # Simulate missing Groq key / retrieval-only regardless of current env
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    try:
        from app.routes import rag as backend_rag_routes

        if backend_rag_routes._engine is not None:
            llm = getattr(backend_rag_routes._engine, "llm", None)
            if llm is not None:
                llm.api_key = ""
                llm._client = None
    except Exception:
        pass
    try:
        import router as rag_router_mod

        if getattr(rag_router_mod, "_engine", None) is not None:
            llm = getattr(rag_router_mod._engine, "llm", None)
            if llm is not None:
                llm.api_key = ""
                llm._client = None
    except Exception:
        pass

    res = client.post("/api/rag/ask", json={"query": "Which incidents were HIGH risk?", "worker_id": 1})
    assert res.status_code == 200
    body = res.json()
    assert body["answer"]
    assert isinstance(body["citations"], list)
    assert body["llm_used"] is False  # retrieval-only with missing key


def test_session_summary_still_works():
    assert client.get("/api/rag/sessions/RE-003/summary").status_code == 200