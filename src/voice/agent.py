"""LiveKit voice worker entrypoint (plan §4.1, §5).

Dials out to LiveKit and registers (no exposed port). Wires Silero VAD →
Whisper STT (SI/TA/EN, Deepgram optional for EN) → fast-path LLM → edge-tts
(SI/TA/EN, no API key) with barge-in support.
Requires the ``voice`` extra (``pip install -e '.[voice]'``) and LiveKit keys.

Run: ``python -m src.voice.agent``
"""

from __future__ import annotations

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


def main() -> None:
    # NOTE: ``cli.run_app`` owns its own event loop, so it must be called from a
    # synchronous context — never from inside ``asyncio.run`` (that raised
    # "event loop is already running" and the worker never started).
    if not _require_voice_config():
        return
    try:
        from livekit.agents import AutoSubscribe, JobContext, WorkerOptions, cli
        from livekit.agents.voice import Agent, AgentSession
    except Exception as exc:  # pragma: no cover
        log.error(
            f"livekit-agents not installed ({exc}). Install voice extras: "
            "pip install -e '.[voice]'"
        )
        return

    async def entrypoint(ctx: JobContext) -> None:  # type: ignore
        await ctx.connect(auto_subscribe=AutoSubscribe.AUDIO_ONLY)
        log.info(f"Voice worker connected to room {ctx.room.name}")
        await warm_start()

        from src.voice.livekit_pipeline import build_session

        # VAD → STT (si/ta/en) → fast-path LLM (adapter) → edge-tts, with barge-in.
        session: AgentSession = build_session(AgentSession, Agent)
        await session.start(room=ctx.room)

    cli.run_app(WorkerOptions(entrypoint_fnc=entrypoint))


if __name__ == "__main__":
    main()
