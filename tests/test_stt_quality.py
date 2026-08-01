"""Pure STT safety checks that run without audio models or network keys."""

from src.voice.stt import (
    AudioQuality,
    STTResult,
    _collapse_repeats,
    _detected_language,
    _script_ratios,
    transcribe_detailed,
    transcript_quality,
)


def test_stt_empty_audio_is_explicitly_rejected():
    result = transcribe_detailed(b"", language="si", ui_hint="si")
    assert isinstance(result, STTResult)
    assert result.rejected_reason == "audio_too_short"
    assert result.needs_confirmation


def test_repetition_and_script_signals_are_safe():
    assert _collapse_repeats("ගමන් ගමන් ගමන් බලපත්‍රය") == "ගමන් බලපත්‍රය"
    assert _detected_language("ගමන් බලපත්‍රය අලුත් කරන්නේ කෙසේද?", "auto") == "si"
    assert _detected_language("கடவுச்சீட்டை புதுப்பிப்பது எப்படி?", "auto") == "ta"
    assert _script_ratios("How do I apply?")["en"] > 0.5


def test_low_quality_transcript_requires_confirmation():
    quality = AudioQuality(speech_ratio=0.11, snr_db=1.0, clipped=True)
    score = transcript_quality("ගාල්ලෙන් ගාල්ලෙන් ගාල්ලෙන්", "si", quality)
    assert score < 0.42


def test_excessively_long_audio_is_rejected_before_inference(monkeypatch):
    import src.voice.stt as stt

    monkeypatch.setattr(
        stt,
        "_audio_quality",
        lambda audio: AudioQuality(speech_ratio=0.5, duration_ms=120_001),
    )
    result = transcribe_detailed(b"audio" * 200, language="si", ui_hint="si")
    assert result.rejected_reason == "audio_too_long"
    assert result.needs_confirmation


def test_low_quality_sinhala_candidate_falls_back_before_acceptance(monkeypatch):
    import src.voice.stt as stt

    monkeypatch.setattr(
        stt, "_audio_quality",
        lambda audio: AudioQuality(speech_ratio=0.6, snr_db=1, clipped=True, duration_ms=500),
    )
    monkeypatch.setattr(stt, "_finetuned_si", lambda audio: "hello hello hello")
    monkeypatch.setattr(stt, "_groq_transcribe", lambda *args: "ගමන් බලපත්‍රය අලුත් කරන්නේ කෙසේද?")
    monkeypatch.setattr(stt.settings, "groq_api_key", "test-key")

    result = stt.transcribe_detailed(b"audio" * 100, language="si", ui_hint="si")
    assert result.engine == "groq"
    assert result.text == "ගමන් බලපත්‍රය අලුත් කරන්නේ කෙසේද?"
    assert result.rejected_reason is None
