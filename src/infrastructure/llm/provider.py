"""Provider-neutral LLM chain (plan §2):

- ``get_chat_llm``      → configured primary (Gemini by default, AgentRouter when explicitly selected).
- ``get_router_llm``    → Llama 3.3 70B on Groq for routing / classification.
- ``get_guardrail_llm`` → Llama 3.1 8B on Groq for the fast guardrail.
- ``get_fast_chat_llm`` → Groq/OpenRouter/AgentRouter for the voice fast path.

The gateway adapters are OpenAI-compatible and all factories are cached. AgentRouter
is never selected merely because a key exists for the primary path; explicitly set
``LLM_PRIMARY_PROVIDER=agentrouter`` after comparing quality and latency.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from src.infrastructure.config import settings
from src.infrastructure.log import get_logger

log = get_logger(__name__)


class LLMNotConfiguredError(RuntimeError):
    """Raised when no LLM credentials are available for the requested role."""


@lru_cache
def get_chat_llm(temperature: float = 0.3) -> Any:
    """Primary synthesis model, selected by configuration."""
    if settings.llm_primary_provider.strip().lower() == "agentrouter":
        if settings.has_agentrouter():
            return _agentrouter_llm(settings.agentrouter_chat_model, temperature, streaming=True)
        log.warning("LLM_PRIMARY_PROVIDER=agentrouter but AGENTROUTER_API_KEY is not configured; trying Gemini")
    if not settings.has_gemini():
        raise LLMNotConfiguredError(
            "No primary synthesis LLM is configured — set GEMINI_API_KEY or select AgentRouter with AGENTROUTER_API_KEY."
        )
    from langchain_google_genai import ChatGoogleGenerativeAI

    return ChatGoogleGenerativeAI(
        model=settings.gemini_chat_model,
        google_api_key=settings.gemini_api_key,
        temperature=temperature,
        convert_system_message_to_human=False,
    )


def _groq_llm(model: str, temperature: float, streaming: bool) -> Any:
    from langchain_groq import ChatGroq

    return ChatGroq(
        model=model,
        api_key=settings.groq_api_key,
        temperature=temperature,
        streaming=streaming,
    )


def _openrouter_llm(model: str, temperature: float, streaming: bool) -> Any:
    from langchain_openai import ChatOpenAI

    return ChatOpenAI(
        model=model,
        api_key=settings.openrouter_api_key,
        base_url="https://openrouter.ai/api/v1",
        temperature=temperature,
        streaming=streaming,
    )


def _agentrouter_llm(model: str, temperature: float, streaming: bool) -> Any:
    """Create an OpenAI-compatible AgentRouter client without exposing its key."""
    if not settings.has_agentrouter():
        raise LLMNotConfiguredError("AGENTROUTER_API_KEY is not configured.")
    from langchain_openai import ChatOpenAI

    return ChatOpenAI(
        model=model,
        api_key=settings.agentrouter_api_key,
        base_url=settings.agentrouter_base_url.rstrip("/"),
        temperature=temperature,
        streaming=streaming,
    )


def _gemini_llm(temperature: float) -> Any:
    from langchain_google_genai import ChatGoogleGenerativeAI

    return ChatGoogleGenerativeAI(
        model=settings.gemini_chat_model,
        google_api_key=settings.gemini_api_key,
        temperature=temperature,
        convert_system_message_to_human=False,
    )


def _fast_llm(model: str, temperature: float, streaming: bool) -> Any:
    """Groq → OpenRouter → Gemini failover.

    Groq/OpenRouter give the lowest-latency routing/guardrail/voice path, but
    when neither key is present we fall back to Gemini so the platform still
    runs end-to-end (routing, query translation, guardrail) with a single key.
    """
    if settings.has_groq():
        try:
            return _groq_llm(model, temperature, streaming)
        except Exception as exc:  # pragma: no cover - defensive
            log.warning(f"Groq init failed ({exc}); falling back to OpenRouter")
    if settings.openrouter_api_key:
        return _openrouter_llm(settings.openrouter_router_model, temperature, streaming)
    if settings.has_agentrouter():
        return _agentrouter_llm(settings.agentrouter_router_model, temperature, streaming)
    if settings.has_gemini():
        log.info("No Groq/OpenRouter key; using Gemini for the fast-path LLM")
        return _gemini_llm(temperature)
    raise LLMNotConfiguredError(
        "No fast-path LLM configured — set GROQ_API_KEY, OPENROUTER_API_KEY, "
        "AGENTROUTER_API_KEY, or GEMINI_API_KEY."
    )


@lru_cache
def get_router_llm(temperature: float = 0.0) -> Any:
    return _fast_llm(settings.groq_router_model, temperature, streaming=False)


@lru_cache
def get_guardrail_llm(temperature: float = 0.0) -> Any:
    return _fast_llm(settings.groq_guardrail_model, temperature, streaming=False)


@lru_cache
def get_fast_chat_llm(temperature: float = 0.4) -> Any:
    return _fast_llm(settings.groq_router_model, temperature, streaming=True)


def any_llm_available() -> bool:
    return settings.has_gemini() or settings.has_groq() or bool(settings.openrouter_api_key) or settings.has_agentrouter()
