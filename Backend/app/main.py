from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import APP_VERSION, CORS_ORIGINS
from app.errors import install_error_handlers
from app.logging_config import configure_logging
from app.middleware import AuthMiddleware, RateLimitMiddleware, RequestContextMiddleware
from app.routes.admin import router as admin_router
from app.routes.analyze import router as analyze_router
from app.routes.auth import router as auth_router
from app.routes.events import router as events_router
from app.routes.health import router as health_router
from app.routes.incidents import router as incidents_router
from app.routes.pipeline import router as pipeline_router
from app.routes.rag import get_rag_router, router as rag_status_router
from app.routes.reports import router as reports_router
from app.routes.risks import router as risks_router
from app.routes.summary import router as summary_router
from app.routes.video import router as video_router
from app.routes.workers import router as workers_router
from app.services.video_jobs import store as job_store
from app.startup import initialize_runtime

logger = logging.getLogger("ai_sentinel.lifecycle")


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    initialize_runtime()
    try:
        job_store._ensure_worker()
    except Exception:
        pass
    logger.info(
        "application_startup version=%s",
        APP_VERSION,
        extra={"event": "application_startup"},
    )
    try:
        yield
    finally:
        try:
            summary = job_store.shutdown()
            logger.info(
                "application_shutdown worker_stopped=%s queued=%s running=%s",
                summary["worker_stopped"],
                summary["interrupted_queued"],
                summary["cancel_requested_running"],
                extra={"event": "application_shutdown"},
            )
        except Exception as exc:
            logger.error(
                "application_shutdown_failed type=%s",
                type(exc).__name__,
                extra={"event": "application_shutdown_failed"},
            )


app = FastAPI(title="AI Sentinel Backend", version=APP_VERSION, lifespan=lifespan)
install_error_handlers(app)
app.add_middleware(AuthMiddleware)
app.add_middleware(RateLimitMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(CORS_ORIGINS),
    allow_credentials=True,
    allow_methods=["GET", "HEAD", "POST", "DELETE", "OPTIONS"],
    allow_headers=["*"],
    expose_headers=[
        "Accept-Ranges",
        "Content-Length",
        "Content-Range",
        "Retry-After",
        "X-RateLimit-Limit",
        "X-RateLimit-Remaining",
        "X-Request-ID",
    ],
)
app.add_middleware(RequestContextMiddleware)

app.include_router(health_router, prefix="/api")
app.include_router(auth_router, prefix="/api")
app.include_router(admin_router, prefix="/api")
app.include_router(events_router, prefix="/api")
app.include_router(risks_router, prefix="/api")
app.include_router(summary_router, prefix="/api")
app.include_router(workers_router, prefix="/api")
app.include_router(analyze_router, prefix="/api")
app.include_router(pipeline_router, prefix="/api")
app.include_router(video_router, prefix="/api")
app.include_router(reports_router, prefix="/api")
app.include_router(incidents_router, prefix="/api")
app.include_router(rag_status_router, prefix="/api")
app.include_router(get_rag_router(), prefix="/api")
app.include_router(get_rag_router())


@app.get("/")
def root():
    return {
        "project": "AI Sentinel",
        "status": "running",
        "version": APP_VERSION,
        "docs": "/docs",
        "analysis": "/api/analyze",
        "rag_copilot": "/api/rag/health",
    }
