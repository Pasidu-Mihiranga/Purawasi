"""Direct agent (plan-improvements W4) — warm, tool-less replies for greetings /
small-talk and graceful out-of-scope redirects. Streams tokens like the main
synthesis path so the UI renders identically."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

from src.agents.prompts import DIRECT_PROMPT, REDIRECT_PROMPT
from src.agents.state import GraphState
from src.infrastructure.config import settings
from src.infrastructure.log import get_logger

log = get_logger(__name__)

_FALLBACK_SMALLTALK = {
    "en": "Hello! I'm Purawasi. I can help you with Sri Lankan government services like "
    "passports, NIC, certificates, land, vehicles, business registration, and welfare. "
    "What would you like to do?",
    "si": "ආයුබෝවන්! මම පුරවැසි. ගමන් බලපත්‍ර, හැඳුනුම්පත්, සහතික, ඉඩම්, වාහන, ව්‍යාපාර "
    "ලියාපදිංචිය සහ සුභසාධන වැනි ශ්‍රී ලංකා රාජ්‍ය සේවා සඳහා මට ඔබට උදව් කළ හැක. කුමක් කරමුද?",
    "ta": "வணக்கம்! நான் புரவசி. கடவுச்சீட்டு, அடையாள அட்டை, சான்றிதழ்கள், நிலம், வாகனம், "
    "வணிகப் பதிவு மற்றும் நலன்புரி போன்ற இலங்கை அரசு சேவைகளுக்கு உதவ முடியும். என்ன செய்யலாம்?",
    "singlish": "Ayubowan! Mama Purawasi. Passport, NIC, certificates, idam, vahana, business "
    "registration saha welfare wage Sri Lanka rajaye sewa walata mata oyata udaw karanna puluwan. "
    "Mokakda karanna oneda?",
}

_FALLBACK_REDIRECT = {
    "en": "I'm sorry, I can't help with that — I focus on Sri Lankan government services like "
    "passports, NIC, certificates, land, vehicles, business, and welfare. Is there a government "
    "service I can help you with?",
    "si": "සමාවන්න, ඒ ගැන මට උදව් කළ නොහැක — මම ශ්‍රී ලංකා රාජ්‍ය සේවා (ගමන් බලපත්‍ර, හැඳුනුම්පත්, "
    "සහතික, ඉඩම්, වාහන, ව්‍යාපාර, සුභසාධන) කෙරෙහි අවධානය යොමු කරමි. රාජ්‍ය සේවාවක් ගැන උදව් කරන්නද?",
    "ta": "மன்னிக்கவும், அதில் உதவ முடியாது — நான் இலங்கை அரசு சேவைகளில் (கடவுச்சீட்டு, அடையாள "
    "அட்டை, சான்றிதழ், நிலம், வாகனம், வணிகம், நலன்புரி) கவனம் செலுத்துகிறேன். ஏதேனும் அரசு சேவை "
    "தேவையா?",
    "singlish": "Samawenna, eka gana mata udaw karanna ba — mama Sri Lanka rajaye sewa (passport, "
    "NIC, certificates, idam, vahana, business, welfare) gana thamai help karanne. Rajaye sewawak "
    "gana udaw karannada?",
}


async def _stream_llm(prompt: str) -> AsyncIterator[str] | None:
    try:
        from langchain_core.messages import HumanMessage

        from src.infrastructure.llm.provider import get_fast_chat_llm

        llm = get_fast_chat_llm()

        async def _gen():
            async for chunk in llm.astream([HumanMessage(content=prompt)]):
                text = getattr(chunk, "content", "") or ""
                if text:
                    yield text

        return _gen()
    except Exception as exc:
        log.debug(f"direct_agent LLM unavailable: {exc}")
        return None


async def answer_smalltalk(state: GraphState) -> AsyncIterator[str]:
    prompt = DIRECT_PROMPT.format(language=state.language, message=state.message)
    gen = await _stream_llm(prompt)
    if gen is None:
        yield _FALLBACK_SMALLTALK.get(state.language, _FALLBACK_SMALLTALK["en"])
        return
    produced = False
    try:
        async with asyncio.timeout(settings.model_call_timeout_seconds):
            async for tok in gen:
                produced = True
                yield tok
    except Exception as exc:
        log.debug(f"smalltalk LLM timed out or failed: {exc}")
    if not produced:
        yield _FALLBACK_SMALLTALK.get(state.language, _FALLBACK_SMALLTALK["en"])


async def answer_redirect(state: GraphState) -> AsyncIterator[str]:
    prompt = REDIRECT_PROMPT.format(language=state.language, message=state.message)
    gen = await _stream_llm(prompt)
    if gen is None:
        yield _FALLBACK_REDIRECT.get(state.language, _FALLBACK_REDIRECT["en"])
        return
    produced = False
    try:
        async with asyncio.timeout(settings.model_call_timeout_seconds):
            async for tok in gen:
                produced = True
                yield tok
    except Exception as exc:
        log.debug(f"redirect LLM timed out or failed: {exc}")
    if not produced:
        yield _FALLBACK_REDIRECT.get(state.language, _FALLBACK_REDIRECT["en"])
