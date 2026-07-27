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

    # STT safety gates. These are deliberately conservative: an uncertain
    # transcript should be retried/confirmed instead of silently becoming a
    # government-service query with invented words.
    stt_min_audio_bytes: int = 200
    stt_min_speech_ratio: float = 0.08
    stt_min_transcript_quality: float = 0.42
    stt_max_transcript_chars: int = 1200
    stt_max_audio_ms: int = 120_000

    # TTS — edge-tts Sri Lankan voices (no API key)
    tts_voices: dict[str, str] = field(default_factory=lambda: {
        "en": "en-US-JennyNeural",
        "si": "si-LK-SameeraNeural",
        "ta": "ta-LK-SaranyaNeural",
    })


VOICE_CONFIG = VoiceConfig()
