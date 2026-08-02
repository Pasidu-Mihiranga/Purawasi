"""Liveness + tool-availability introspection (plan §14)."""

from __future__ import annotations

from fastapi import APIRouter

from src import __version__
from src.api.schemas import HealthResponse
from src.infrastructure.config import settings
from src.infrastructure.llm.provider import any_llm_available

router = APIRouter(tags=["health"])


@router.get("/health/ready")
async def readiness():
    """Readiness probe: actually checks downstream dependencies with short timeouts
    so a load balancer can tell 'process up' from 'able to serve'. Returns 503 if a
    required dependency (the relational store) is unreachable."""
    import asyncio

    checks: dict[str, bool] = {}

    async def _check_db() -> bool:
        try:
            from src.infrastructure.db.store import get_store

            await asyncio.wait_for(get_store().count("chat_sessions"), timeout=2.0)
            return True
        except Exception:
            return False

    checks["database"] = await _check_db()
    checks["llm"] = any_llm_available()
    checks["qdrant"] = settings.has_qdrant()
    checks["keycloak"] = not settings.has_keycloak() or bool(settings.keycloak_jwks_url)

    ready = checks["database"]  # the store is the only hard requirement
    status_code = 200 if ready else 503
    from fastapi.responses import JSONResponse

    return JSONResponse({"ready": ready, "checks": checks}, status_code=status_code)


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        version=__version__,
        services={
            "gemini": settings.has_gemini(),
            "agentrouter": settings.has_agentrouter(),
            "groq": settings.has_groq(),
            "openrouter": bool(settings.openrouter_api_key),
            "qdrant": settings.has_qdrant(),
            "supabase": settings.has_supabase(),
            "langfuse": bool(settings.langfuse_secret_key),
            "tavily": bool(settings.tavily_api_key),
            "livekit": bool(settings.livekit_url),
            "whisper": True,
            "deepgram": bool(settings.deepgram_api_key),
            "redis": bool(settings.redis_url),
            "keycloak": settings.has_keycloak(),
            "whatsapp": bool(
                settings.whatsapp_access_token and settings.whatsapp_phone_number_id
            ),
            "telegram": bool(settings.telegram_bot_token),
        },
        tools={
            "llm": any_llm_available(),
            "rag": True,
            "memory": True,
            "ocr": True,
            "web": bool(settings.tavily_api_key),
            "voice": bool(settings.livekit_url),
            "stt": True,
            "tts": True,
            "auth": True,
            "whatsapp_webhook": bool(
                settings.whatsapp_app_secret and settings.whatsapp_verify_token
            ),
            "telegram_webhook": bool(
                settings.telegram_bot_token and settings.telegram_webhook_secret
            ),
        },
    )
