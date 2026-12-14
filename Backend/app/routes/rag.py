"""
AI-SENTINEL Backend - RAG Copilot Integration Router
Connects the FastAPI backend to the Generative AI / RAG Safety Copilot.
Supports direct embedded in-process execution as well as external microservice forwarding.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from fastapi import APIRouter

# Locate RAG directory relative to project root
PROJECT_ROOT = Path(__file__).resolve().parents[6]
RAG_DIR = PROJECT_ROOT / "4_CODE" / "11_GENERATIVE_AI"

# External microservice URL override (optional)
RAG_SERVICE_URL = os.getenv("AI_SENTINEL_RAG_URL", "").rstrip("/")

router = APIRouter(prefix="/rag", tags=["RAG Generative AI Copilot Gateway"])

# Try loading the in-process RAG router
_embedded_router = None
_embedded_load_error = None
_rag_module = None

if str(RAG_DIR) not in sys.path and RAG_DIR.exists():
    sys.path.insert(0, str(RAG_DIR))

try:
    import router as _rag_mod
    _rag_module = _rag_mod
    _embedded_router = getattr(_rag_mod, "router", None)
    _engine = getattr(_rag_mod, "_engine", None)
except Exception as exc:
    _embedded_load_error = str(exc)
    _embedded_router = None
    _engine = None

FULL_RAG_CAPABILITIES = [
    "rag/health",
    "rag/ask",
    "rag/incidents/search",
    "rag/documents/search",
    "rag/sessions/{session_id}/summary",
    "rag/reports/generate",
    "rag/ingest",
]


@router.get("/status")
def rag_integration_status():
    """Reports RAG gateway readiness.

    Existing fields are preserved for backward compatibility. The additive
    fields below distinguish embedded-router availability, retrieval
    availability, LLM configuration, fallback mode, and actually mounted
    RAG capabilities so clients never infer capability from HTTP 200 alone.
    """
    router_mounted = _embedded_router is not None
    retrieval_mode = None
    incidents_indexed = None
    documents_indexed = None
    llm_available = False
    llm_provider = None
    llm_status = None
    notice = None

    if router_mounted and _engine is not None:
        try:
            retrieval_mode = _engine.get_retrieval_mode()
        except Exception as exc:
            notice = f"Could not resolve retrieval mode: {exc}"
        try:
            if _engine.retriever.chroma.is_active():
                incidents_indexed = _engine.retriever.chroma.incidents_col.count()
                documents_indexed = _engine.retriever.chroma.docs_col.count()
            else:
                incidents_indexed = len(_engine.retriever.incidents)
                documents_indexed = len(_engine.retriever.docs)
        except Exception as exc:
            notice = f"Could not resolve indexed counts: {exc}"
        try:
            llm_status = _engine.llm.runtime_status() if hasattr(_engine.llm, "runtime_status") else {
                "configured": bool(_engine.llm.is_available()),
                "provider_available": bool(_engine.llm.is_available()),
                "model": getattr(_engine.llm, "model_name", None),
                "client_initialized": bool(_engine.llm.is_available()),
                "init_error": None,
            }
            llm_available = bool(llm_status.get("provider_available"))
            llm_provider = "Groq"
        except Exception as exc:
            llm_status = {"configured": False, "provider_available": False, "model": None, "client_initialized": False, "init_error": type(exc).__name__}
            notice = f"Could not resolve LLM availability: {type(exc).__name__}"

    retrieval_available = router_mounted and retrieval_mode is not None
    retrieval_only_fallback = bool(retrieval_available and not llm_available)
    capabilities = ["rag/status"]
    if router_mounted:
        capabilities = capabilities + list(FULL_RAG_CAPABILITIES)

    # Capability-driven contract: report the routes that are actually mounted
    # plus the bounds/retry/error policy, so clients never guess.
    gateway_policy = None
    mounted_routes = []
    if router_mounted and _rag_module is not None:
        try:
            if hasattr(_rag_module, "get_gateway_policy"):
                gateway_policy = _rag_module.get_gateway_policy()
            if hasattr(_rag_module, "get_mounted_routes"):
                mounted_routes = [
                    {"method": r["method"], "path": "/api" + r["path"]}
                    for r in _rag_module.get_mounted_routes()
                ]
        except Exception as exc:
            notice = f"Could not resolve gateway contract: {exc}"
    if not mounted_routes:
        mounted_routes = [{"method": "GET", "path": "/api/rag/status"}]

    gateway_contract = {
        "version": (gateway_policy or {}).get("version", "1.0"),
        "base_mounts": ["/api", ""],
        "routes": mounted_routes,
        "capabilities": capabilities,
        "request_limits": (gateway_policy or {}).get("limits"),
        "retry_policy": (gateway_policy or {}).get("retry_policy"),
        "error_schema": (gateway_policy or {}).get("error_schema"),
    }

    return {
        "gateway": "AI-SENTINEL Backend RAG Gateway",
        "external_service_configured": bool(RAG_SERVICE_URL),
        "external_service_url": RAG_SERVICE_URL or None,
        "embedded_available": _embedded_router is not None,
        "embedded_error": _embedded_load_error,
        "rag_source_path": str(RAG_DIR),
        "router_mounted": router_mounted,
        "retrieval_available": retrieval_available,
        "retrieval_mode": retrieval_mode,
        "incidents_indexed": incidents_indexed,
        "documents_indexed": documents_indexed,
        "llm_provider": llm_provider,
        "llm_available": llm_available,
        "llm_configured": bool((llm_status or {}).get("configured")) if router_mounted and _engine is not None else False,
        "llm_client_initialized": bool((llm_status or {}).get("client_initialized")) if router_mounted and _engine is not None else False,
        "llm_model": (llm_status or {}).get("model") if router_mounted and _engine is not None else None,
        "llm_init_error": (llm_status or {}).get("init_error") if router_mounted and _engine is not None else None,
        "retrieval_only_fallback": retrieval_only_fallback,
        "capabilities": capabilities,
        "gateway_contract": gateway_contract,
        "notice": notice,
    }


def get_rag_router() -> APIRouter:
    """Returns the unified router containing all RAG endpoints."""
    if _embedded_router is not None:
        return _embedded_router
    return router
