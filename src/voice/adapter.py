"""Voice fast-path adapter (plan §4.1, §5).

Bypasses the full multi-agent graph for a sub-2s latency budget: a single
streaming LLM call grounded by a time-boxed RAG + memory fetch. Rich workflows
(checklists, journey, document validation) stay on the text path.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

from src.agents.language import detect_language
from src.agents.prompts import NO_CONTEXT_PROMPT, SYNTHESIS_PROMPT
from src.infrastructure.log import get_logger
from src.voice.config import VOICE_CONFIG

log = get_logger(__name__)


async def _timeboxed_memory(user_id: str, query: str) -> list[dict]:
    """Off-thread, time-capped memory fetch so the event loop never blocks."""
    try:
        from src.memory.memory_ops import recall

        return await asyncio.wait_for(
            recall(user_id, query), timeout=VOICE_CONFIG.memory_fetch_timeout_ms / 1000
        )
    except (TimeoutError, Exception) as exc:  # noqa: BLE001
        log.debug(f"Voice memory fetch skipped: {exc}")
        return []


async def achat_stream_fast(
    text: str, user_id: str, language: str | None = None
) -> AsyncIterator[str]:
    language = language or detect_language(text)

    # Quick grounding (best-effort, non-blocking on failure).
    context = ""
    sources_n = 0
    try:
        from src.services.chat_service import rag

        chunks = await asyncio.to_thread(rag.retrieve, text)
        context = rag.format_context(chunks)
        sources_n = len(chunks)
    except Exception as exc:  # pragma: no cover
        log.debug(f"Voice RAG skipped: {exc}")

    memory = await _timeboxed_memory(user_id, text)
    mem_text = "\n".join(f"- {m.get('text', '')}" for m in memory) or "(none)"

    if context:
        prompt = SYNTHESIS_PROMPT.format(
            language=language,
            context=context,
            memory=mem_text,
            message=text,
            district="not specified",
        )
    else:
        prompt = NO_CONTEXT_PROMPT.format(language=language, message=text)

    log.info(f"Voice fast path: lang={language}, sources={sources_n}")

    try:
        from langchain_core.messages import HumanMessage

        from src.infrastructure.llm.provider import get_fast_chat_llm

        llm = get_fast_chat_llm()
        async for chunk in llm.astream([HumanMessage(content=prompt)]):
            tok = getattr(chunk, "content", "") or ""
            if tok:
                yield tok
    except Exception as exc:
        log.warning(f"Voice fast LLM failed ({exc}); returning fallback")
        yield "I'm sorry, the voice assistant is not fully configured yet. Please try the text chat."
