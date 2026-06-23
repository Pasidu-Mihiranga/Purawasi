"""Voice pipeline helpers (plan §5): pre-warming + per-turn timings.

The latency observability triangle (plan §15) surfaces the same timings in the
worker log, a Langfuse span, and the browser HUD via a LiveKit data channel.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from src.infrastructure.log import get_logger

log = get_logger(__name__)


@dataclass
class TurnTimings:
    stt_ms: float = 0.0
    memory_ms: float = 0.0
    llm_first_token_ms: float = 0.0
    tts_ms: float = 0.0
    total_ms: float = 0.0
    interrupted: bool = False
    marks: dict[str, float] = field(default_factory=dict)

    def mark(self, name: str) -> None:
        self.marks[name] = time.perf_counter()

    def as_dict(self) -> dict:
        return {
            "stt_ms": round(self.stt_ms, 1),
            "memory_ms": round(self.memory_ms, 1),
            "llm_first_token_ms": round(self.llm_first_token_ms, 1),
            "tts_ms": round(self.tts_ms, 1),
            "total_ms": round(self.total_ms, 1),
            "interrupted": self.interrupted,
        }


async def warm_start() -> None:
    """Prime HTTPS/TLS pools so call #1 isn't slow (plan §5)."""
    try:
        from langchain_core.messages import HumanMessage

        from src.infrastructure.llm.provider import get_fast_chat_llm

        llm = get_fast_chat_llm()
        async for _ in llm.astream([HumanMessage(content="ping")]):
            break
        log.info("Voice worker warm-started")
    except Exception as exc:  # pragma: no cover
        log.debug(f"Warm start skipped: {exc}")
