"""Purawasi FastAPI application entrypoint (plan §13, §14)."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src import __version__
from src.api.routers import (
    admin,
    agents,
    analytics,
    applications,
    channel_webhooks,
    chat,
    citizens,
    documents,
    enrichment,
    graph,
    health,
    me,
    memory,
    preferences,
    scheduling,
    services,
    tasks,
    utilities,
    voice,
)
from src.infrastructure.config import settings
from src.infrastructure.log import get_logger

log = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    import os

    log.info(f"Starting Purawasi API v{__version__} (env={settings.app_env})")
    # Fail fast in production if security secrets are unset/placeholder.
    settings.enforce_production_security()
    # Restore admin metrics from the store so dashboards survive a restart.
    try:
        from src.infrastructure import telemetry

        await telemetry.hydrate_from_store()
    except Exception as exc:  # pragma: no cover
        log.debug(f"telemetry hydrate skipped: {exc}")
    try:
        from src.infrastructure.db.qdrant import get_qdrant
        from src.infrastructure.llm.embeddings import get_kb_embedder, get_memory_embedder

        q = get_qdrant()
        q.ensure_collection(settings.qdrant_kb_collection, get_kb_embedder().dim)
        q.ensure_collection(settings.qdrant_memory_collection, get_memory_embedder().dim)
        q.ensure_collection(settings.qdrant_cag_collection, get_kb_embedder().dim)
        log.info("Vector collections ready")
    except Exception as exc:  # pragma: no cover
        log.warning(f"Vector init skipped: {exc}")
    # Seeding/ingestion is heavy and, with multiple workers, each would run it and
    # race. Run it once as a dedicated job (scripts.seed_services) in production and
    # set SKIP_STARTUP_SEED=1; the in-process seed below is for single-process dev.
    if os.getenv("SKIP_STARTUP_SEED") != "1":
        try:
            from src.services.ingest_service.seed import seed_cag, seed_domain, seed_kb

            seed_kb()
            seed_cag()
            await seed_domain()
        except Exception as exc:  # pragma: no cover
            log.warning(f"Seeding skipped: {exc}")
    if settings.demo_mode:
        try:
            import asyncio

            from src.infrastructure import telemetry
            from src.services.analytics_service.demo import seed_demo_analytics

            telemetry.seed_demo()  # in-memory rings — instant

            # DB seeding can be many inserts over the network — never block startup.
            async def _seed_db_bg() -> None:
                try:
                    await seed_demo_analytics()
                    log.info("Demo analytics data seeded (demo_mode=on)")
                except Exception as exc:  # pragma: no cover
                    log.warning(f"Demo DB seeding skipped: {exc}")

            asyncio.create_task(_seed_db_bg())
        except Exception as exc:  # pragma: no cover
            log.warning(f"Demo seeding skipped: {exc}")
    yield
    log.info("Shutting down Purawasi API")


def create_app() -> FastAPI:
    app = FastAPI(
        title="Purawasi API",
        description="Agentic AI Platform for Government & Citizen Services (Sri Lanka)",
        version=__version__,
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-User-Id", "X-Request-Id", "X-Correlation-Id"],
    )

    # Per-IP rate limiting on the expensive, abusable endpoints (LLM + OCR), to
    # blunt cost-DoS and request floods. Tunable via RATE_LIMIT_PER_MINUTE.
    import os

    from fastapi import Request
    from fastapi.responses import JSONResponse

    from src.infrastructure.security.ratelimit import RateLimiter

    _per_min = int(os.getenv("RATE_LIMIT_PER_MINUTE", "60"))
    _limiter = RateLimiter(max_events=_per_min, per_seconds=60)
    _limited_prefixes = ("/chat", "/voice/ask", "/documents/upload")

    @app.middleware("http")
    async def _rate_limit_mw(request: Request, call_next):
        if request.method == "POST" and request.url.path.startswith(_limited_prefixes):
            ip = request.client.host if request.client else "unknown"
            allowed, retry_after = _limiter.check(f"{request.url.path}:{ip}")
            if not allowed:
                return JSONResponse(
                    {"detail": "Rate limit exceeded. Please slow down."},
                    status_code=429,
                    headers={"Retry-After": str(int(retry_after) + 1)},
                )
        return await call_next(request)

    @app.middleware("http")
    async def _telemetry_mw(request, call_next):
        """Per-request latency + error capture (plan-improvements W3)."""
        import time as _t
        import uuid as _u

        from src.infrastructure import telemetry

        rid = request.headers.get("x-request-id") or _u.uuid4().hex[:12]
        start = _t.perf_counter()
        try:
            response = await call_next(request)
        except Exception as exc:  # pragma: no cover
            await telemetry.record_error(
                f"{request.method} {request.url.path}", repr(exc), request_id=rid
            )
            raise
        response.headers["X-Request-Id"] = rid
        response.headers["X-Response-Time-Ms"] = str(
            round((_t.perf_counter() - start) * 1000, 1)
        )
        return response

    app.include_router(health.router)
    app.include_router(citizens.router)
    app.include_router(channel_webhooks.router)
    app.include_router(chat.router)
    app.include_router(graph.router)
    app.include_router(memory.router)
    app.include_router(preferences.router)
    app.include_router(me.router)
    app.include_router(services.router)
    app.include_router(applications.router)
    app.include_router(documents.router)
    app.include_router(voice.router)
    app.include_router(enrichment.router)
    app.include_router(utilities.router)
    app.include_router(analytics.router)
    app.include_router(scheduling.router)
    app.include_router(tasks.router)
    app.include_router(admin.router)
    app.include_router(agents.router)
    return app


app = create_app()


@app.get("/")
async def root():
    return {"name": "Purawasi", "version": __version__, "docs": "/docs"}
