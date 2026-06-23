"""Voice pipeline tuning (plan §5, §15)."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class VoiceConfig:
    # End-of-utterance (EOU) policy
    vad_threshold: float = 0.5
    silence_threshold_ms: int = 600
    min_endpointing_delay_ms: int = 200

    latency_budget_ms: int = 2000
    memory_fetch_timeout_ms: int = 150

    # STT — Deepgram optional (English); Whisper primary for SI/TA/EN
    deepgram_model: str = "nova-2"
    stt_languages: tuple[str, ...] = ("en", "si", "ta")
    deepgram_supported: tuple[str, ...] = ("en",)

    # TTS — edge-tts Sri Lankan voices (no API key)
    tts_voices: dict[str, str] = field(default_factory=lambda: {
        "en": "en-US-JennyNeural",
        "si": "si-LK-SameeraNeural",
        "ta": "ta-LK-SaranyaNeural",
    })


VOICE_CONFIG = VoiceConfig()
