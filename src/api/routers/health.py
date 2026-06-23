"""Liveness + tool-availability introspection (plan §14)."""

from __future__ import annotations

from fastapi import APIRouter

from src import __version__
from src.api.schemas import HealthResponse
from src.infrastructure.config import settings
from src.infrastructure.llm.provider import any_llm_available

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        version=__version__,
        services={
            "gemini": settings.has_gemini(),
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
        },
    )
