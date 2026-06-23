"""Text-to-speech via Microsoft Edge TTS — Sinhala (si-LK), Tamil (ta-LK), English.

Browser SpeechSynthesis lacks reliable si-LK / ta-LK voices; this module serves
all Sinhala/Tamil playback through native Sri Lankan neural voices.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Iterator

from src.infrastructure.log import get_logger
from src.voice.config import VOICE_CONFIG

log = get_logger(__name__)

# Strip markdown / URLs / emoji so TTS reads natural Sinhala prose.
_MD_LINK = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_URL = re.compile(r"https?://\S+")
_MD_CHARS = re.compile(r"[*_#>`|]")
_EMOJI = re.compile(
    "["
    "\U0001f300-\U0001f9ff"
    "\u2600-\u26ff"
    "\u2700-\u27bf"
    "]+",
    flags=re.UNICODE,
)


def _clean_for_tts(text: str) -> str:
    t = (text or "").strip()
    if not t:
        return ""
    t = _MD_LINK.sub(r"\1", t)
    t = _URL.sub("", t)
    t = _MD_CHARS.sub("", t)
    t = _EMOJI.sub("", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def synthesize(text: str, language: str = "en") -> bytes:
    cleaned = _clean_for_tts(text)
    if not cleaned:
        return b""
    try:
        return asyncio.run(_synthesize_async(cleaned, language))
    except Exception as exc:  # pragma: no cover
        log.warning(f"Edge TTS failed ({exc})")
        return b""


async def _synthesize_async(text: str, language: str) -> bytes:
    import edge_tts

    voice = VOICE_CONFIG.tts_voices.get(language, VOICE_CONFIG.tts_voices["en"])
    # Slightly slower rate helps Sinhala/Tamil clarity on phone speakers.
    rate = "-8%" if language in ("si", "ta") else "+0%"
    communicate = edge_tts.Communicate(text, voice, rate=rate)
    chunks: list[bytes] = []
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            chunks.append(chunk["data"])
    return b"".join(chunks)


def stream_synthesize(text_chunks: Iterator[str], language: str = "en") -> Iterator[bytes]:
    for chunk in text_chunks:
        cleaned = _clean_for_tts(chunk)
        if cleaned:
            yield synthesize(cleaned, language)
