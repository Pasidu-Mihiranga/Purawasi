"""LiveKit AgentSession wiring (optional, experimental).

The **supported** browser voice path is the HTTP fast-path — `/voice/stt`,
`/voice/ask` (SSE), and `/voice/tts` — driven by `ui/src/lib/voice.ts`. That path
works without LiveKit and is what the web app uses today.

This module assembles a LiveKit `AgentSession` (Silero VAD → Whisper STT → fast
LLM → edge-tts) for real-time telephony-style calls. It requires the ``voice``
extra (``pip install -e '.[voice]'``) and live LiveKit credentials, and must be
smoke-tested against the installed ``livekit-agents`` version before use — the
plugin base-class surface changes across releases.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from src.agents.language import detect_language
from src.infrastructure.log import get_logger
from src.voice.adapter import achat_stream_fast
from src.voice.stt import transcribe
from src.voice.tts import synthesize_async

log = get_logger(__name__)


def _build_stt() -> Any:
    """Non-streaming Whisper STT adapter (si/ta/en) wrapping `voice.stt.transcribe`."""
    from livekit.agents import stt as lk_stt
    from livekit.agents import utils

    class WhisperSTT(lk_stt.STT):
        def __init__(self) -> None:
            super().__init__(
                capabilities=lk_stt.STTCapabilities(streaming=False, interim_results=False)
            )

        async def _recognize_impl(
            self, buffer: Any, *, language: str | None = None, **_: Any
        ) -> Any:
            frame = utils.merge_frames(buffer)
            text = await utils.aio.to_thread(
                transcribe, frame.data.tobytes(), language or "auto", "audio/wav"
            )
            return lk_stt.SpeechEvent(
                type=lk_stt.SpeechEventType.FINAL_TRANSCRIPT,
                alternatives=[lk_stt.SpeechData(text=text or "", language=language or "en")],
            )

    return WhisperSTT()


def _build_tts() -> Any:
    """edge-tts adapter wrapping `voice.tts.synthesize_async`."""
    from livekit.agents import tts as lk_tts

    class EdgeTTS(lk_tts.TTS):
        def __init__(self) -> None:
            super().__init__(
                capabilities=lk_tts.TTSCapabilities(streaming=False),
                sample_rate=24000,
                num_channels=1,
            )

        async def _synthesize(self, text: str) -> bytes:
            return await synthesize_async(text, detect_language(text))

    return EdgeTTS()


def _build_llm() -> Any:
    """Fast-path LLM adapter streaming from `adapter.achat_stream_fast`."""
    from livekit.agents import llm as lk_llm

    class FastLLM(lk_llm.LLM):
        async def stream(self, prompt: str, user_id: str = "voice") -> AsyncIterator[str]:
            async for tok in achat_stream_fast(prompt, user_id):
                yield tok

    return FastLLM()


def build_session(agent_session_cls: Any, agent_cls: Any) -> Any:
    """Assemble an AgentSession with VAD → STT → LLM → TTS and barge-in.

    `agent_session_cls`/`agent_cls` are injected from the worker so this module
    has no hard import-time dependency on a specific livekit-agents layout.
    """
    from livekit.plugins import silero

    session = agent_session_cls(
        vad=silero.VAD.load(),
        stt=_build_stt(),
        llm=_build_llm(),
        tts=_build_tts(),
        allow_interruptions=True,  # barge-in
    )
    log.info("LiveKit AgentSession assembled (VAD → Whisper STT → fast LLM → edge-tts)")
    return session
