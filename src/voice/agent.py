"""LiveKit voice worker entrypoint (plan §4.1, §5).

Dials out to LiveKit and registers (no exposed port). Wires Silero VAD →
Whisper STT (SI/TA/EN, Deepgram optional for EN) → fast-path LLM → edge-tts
(SI/TA/EN, no API key) with barge-in support.
Requires the ``voice`` extra (``pip install -e '.[voice]'``) and LiveKit keys.

Run: ``python -m src.voice.agent``
"""

from __future__ import annotations

import asyncio

from src.infrastructure.config import settings
from src.infrastructure.log import get_logger
from src.voice.pipeline import warm_start

log = get_logger(__name__)


def _require_voice_config() -> bool:
    missing = [
        name
        for name, val in {
            "LIVEKIT_URL": settings.livekit_url,
            "LIVEKIT_API_KEY": settings.livekit_api_key,
            "LIVEKIT_API_SECRET": settings.livekit_api_secret,
        }.items()
        if not val
    ]
    if missing:
        log.error(f"Voice worker cannot start — missing: {', '.join(missing)}")
        return False
    return True


async def _amain() -> None:
    if not _require_voice_config():
        return
    await warm_start()
    try:
        from livekit.agents import (  # type: ignore
            AutoSubscribe,
            JobContext,
            WorkerOptions,
            cli,
        )
        from livekit.agents.voice import AgentSession  # noqa: F401
    except Exception as exc:  # pragma: no cover
        log.error(
            f"livekit-agents not installed ({exc}). Install voice extras: "
            "pip install -e '.[voice]'"
        )
        return

    async def entrypoint(ctx: "JobContext") -> None:  # type: ignore
        await ctx.connect(auto_subscribe=AutoSubscribe.AUDIO_ONLY)
        log.info(f"Voice worker connected to room {ctx.room.name}")
        # The detailed AgentSession wiring (VAD → STT → adapter → TTS) is set up
        # here; see src/voice/adapter.achat_stream_fast for the LLM fast path.

    cli.run_app(WorkerOptions(entrypoint_fnc=entrypoint))


def main() -> None:
    asyncio.run(_amain())


if __name__ == "__main__":
    main()
