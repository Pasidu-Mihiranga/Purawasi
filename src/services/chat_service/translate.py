"""On-demand translation for the whole-page translate toggle.

Translates an answer block to Sinhala / Tamil / English using the fast LLM, with
an in-process LRU cache so re-toggling a message is instant and free. Skips work
when the text is already in the target script. Markdown/URLs are preserved so the
formatted answer (links, lists) still renders after translation.
"""

from __future__ import annotations

import re
from functools import lru_cache

from src.infrastructure.log import get_logger

log = get_logger(__name__)

_LANG_NAME = {"si": "Sinhala", "ta": "Tamil", "en": "English"}
_SI = re.compile(r"[඀-෿]")
_TA = re.compile(r"[஀-௿]")


def _dominant_script(text: str) -> str:
    si = len(_SI.findall(text))
    ta = len(_TA.findall(text))
    letters = sum(1 for c in text if c.isalpha())
    if letters and si / letters > 0.3:
        return "si"
    if letters and ta / letters > 0.3:
        return "ta"
    return "en"


_PROMPT = (
    "Translate the following Sri Lankan government-services text into {lang}. "
    "Keep the meaning exact and the tone simple and official. Preserve all Markdown "
    "formatting, links, numbers, and proper nouns; translate only the prose. Do not "
    "add or remove information. Return ONLY the translation.\n\n---\n{text}\n---"
)


@lru_cache(maxsize=512)
def _cached(text: str, target: str) -> str | None:
    """Sync LLM call, memoized. Returns None on failure so caller keeps original."""
    try:
        from langchain_core.messages import HumanMessage

        from src.infrastructure.llm.provider import get_fast_chat_llm

        llm = get_fast_chat_llm()
        prompt = _PROMPT.format(lang=_LANG_NAME.get(target, "English"), text=text)
        resp = llm.invoke([HumanMessage(content=prompt)])
        out = (getattr(resp, "content", "") or "").strip()
        # Models sometimes echo the prompt's --- fences; strip leading/trailing ones.
        out = re.sub(r"^-{3,}\s*", "", out)
        out = re.sub(r"\s*-{3,}$", "", out).strip()
        return out or None
    except Exception as exc:  # pragma: no cover
        log.debug(f"translate failed: {exc}")
        return None


async def translate_text(text: str, target: str) -> str:
    text = (text or "").strip()
    if not text:
        return ""
    if _dominant_script(text) == target:
        return text  # already in the target script — no-op
    import asyncio

    out = await asyncio.to_thread(_cached, text, target)
    return out or text  # fall back to the original if translation is unavailable
