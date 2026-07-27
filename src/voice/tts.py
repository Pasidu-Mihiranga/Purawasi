"""Text-to-speech via Microsoft Edge TTS — Sinhala (si-LK), Tamil (ta-LK), English.

Browser SpeechSynthesis lacks reliable si-LK / ta-LK voices; this module serves
all Sinhala/Tamil playback through native Sri Lankan neural voices.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import AsyncIterator, Iterator

from src.infrastructure.log import get_logger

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


async def synthesize_async(text: str, language: str = "en") -> bytes:
    """Async-native synthesis — the primary API for async callers (e.g. FastAPI).

    Must be used from request handlers; never call the sync ``synthesize`` wrapper
    from inside a running event loop (it would raise and silently return no audio).
    """
    cleaned = _clean_for_tts(text)
    if not cleaned:
        return b""
    try:
        return await _synthesize_async(cleaned, language)
    except Exception as exc:  # pragma: no cover
        log.warning(f"Edge TTS failed ({exc})")
        return b""


def synthesize(text: str, language: str = "en") -> bytes:
    """Sync wrapper for non-async callers only.

    Raises ``RuntimeError`` if invoked from within a running event loop — call
    ``synthesize_async`` there instead.
    """
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        pass  # no running loop — safe to spin one up
    else:
        raise RuntimeError(
            "tts.synthesize() called from a running event loop; await synthesize_async() instead."
        )
    cleaned = _clean_for_tts(text)
    if not cleaned:
        return b""
    try:
        return asyncio.run(_synthesize_async(cleaned, language))
    except Exception as exc:  # pragma: no cover
        log.warning(f"Edge TTS failed ({exc})")
        return b""


# Per-language voice/rate/pitch are env-tunable so you can pick what sounds most
# natural. Sinhala defaults to the female neural voice (Thilini) at natural speed —
# the previous male voice slowed 8% sounded robotic/dragging. Alternatives:
#   si: si-LK-SameeraNeural (male) · ta: ta-LK-KumarNeural (male)
_VOICE_ENV = {"si": "SINHALA_TTS_VOICE", "ta": "TAMIL_TTS_VOICE", "en": "ENGLISH_TTS_VOICE"}
_DEFAULT_VOICES = {
    "si": "si-LK-ThiliniNeural",
    "ta": "ta-LK-SaranyaNeural",
    "en": "en-US-JennyNeural",
}


def _tts_voice(language: str) -> str:
    import os

    env = _VOICE_ENV.get(language)
    return (env and os.getenv(env)) or _DEFAULT_VOICES.get(
        language, _DEFAULT_VOICES["en"]
    )


async def _synthesize_async(text: str, language: str) -> bytes:
    import os

    import edge_tts

    voice = _tts_voice(language)
    # Natural speed by default (no dragging). Override per deployment if needed.
    rate = os.getenv("TTS_RATE", "+0%")
    pitch = os.getenv("TTS_PITCH", "+0Hz")
    communicate = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch)
    chunks: list[bytes] = []
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            chunks.append(chunk["data"])
    return b"".join(chunks)


async def stream_synthesize_async(
    text_chunks: AsyncIterator[str] | Iterator[str], language: str = "en"
) -> AsyncIterator[bytes]:
    """Synthesize a stream of text chunks within a single event loop (no per-chunk
    loop spin-up). Accepts a sync or async iterator of text."""
    if hasattr(text_chunks, "__aiter__"):
        async for chunk in text_chunks:  # type: ignore[union-attr]
            audio = await synthesize_async(chunk, language)
            if audio:
                yield audio
    else:
        for chunk in text_chunks:  # type: ignore[union-attr]
            audio = await synthesize_async(chunk, language)
            if audio:
                yield audio
