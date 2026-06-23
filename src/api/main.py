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
    chat,
    citizens,
    documents,
    enrichment,
    graph,
    health,
    memory,
    scheduling,
    services,
    utilities,
    voice,
)
from src.infrastructure.config import settings
from src.infrastructure.log import get_logger

log = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info(f"Starting Purawasi API v{__version__} (env={settings.app_env})")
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
        allow_methods=["*"],
        allow_headers=["*"],
    )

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
    app.include_router(chat.router)
    app.include_router(graph.router)
    app.include_router(memory.router)
    app.include_router(services.router)
    app.include_router(applications.router)
    app.include_router(documents.router)
    app.include_router(voice.router)
    app.include_router(enrichment.router)
    app.include_router(utilities.router)
    app.include_router(analytics.router)
    app.include_router(scheduling.router)
    app.include_router(admin.router)
    app.include_router(agents.router)
    return app


app = create_app()


@app.get("/")
async def root():
    return {"name": "Purawasi", "version": __version__, "docs": "/docs"}
