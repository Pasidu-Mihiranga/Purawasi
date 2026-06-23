"""Speech-to-text via Groq Whisper API (preferred), Deepgram, or local Whisper.

Groq handles webm/opus from the browser without ffmpeg and supports Sinhala/Tamil.
UI language is a *hint* (prompt + model pick) — spoken language is auto-detected so
English is not forced into Sinhala script when the header shows සිං.
"""

from __future__ import annotations

import re
import tempfile
from functools import lru_cache

from src.infrastructure.config import settings
from src.infrastructure.log import get_logger
from src.voice.config import VOICE_CONFIG

log = get_logger(__name__)

_LANG_MAP = {"si": "si", "ta": "ta", "en": "en", "auto": None}

# Domain vocabulary nudges Whisper toward Sri Lankan gov-service terms.
_STT_PROMPTS = {
    "si": (
        "පුරවැසි — ශ්‍රී ලංකා රාජ්‍ය සේවා. "
        "ජාතික හැඳුනුම්පත, ගමන් බලපත්‍ර, උපතේ සහතිකය, විවාහ සහතිකය, "
        "ග්‍රාම නිලධාරී."
    ),
    "ta": (
        "புரவசி — இலங்கை அரச சேவைகள். "
        "தேசிய அடையாள அட்டை, கடவுச்சீட்டு, பிறப்பு சான்றிதழ், திருமண சான்றிதழ்."
    ),
    "en": (
        "Purawasi — Sri Lankan government services. "
        "NIC, national identity card, passport, birth certificate, Grama Niladhari."
    ),
}

# Full large-v3 is more reliable for Sinhala/Tamil than turbo.
_INDIC_WHISPER_MODEL = "whisper-large-v3"


def pick_engine(language: str) -> str:
    if settings.groq_api_key:
        return "groq"
    if language == "en" and settings.deepgram_api_key:
        return "deepgram"
    return "whisper"


def transcribe(
    audio: bytes,
    language: str = "auto",
    mimetype: str = "audio/webm",
    ui_hint: str = "en",
) -> str:
    if not audio or len(audio) < 200:
        return ""
    hint = ui_hint if ui_hint in _STT_PROMPTS else "en"
    lang = language if language in _LANG_MAP else "auto"
    engine = pick_engine(lang)
    if engine == "groq":
        try:
            text = _groq_transcribe(audio, lang, mimetype, hint)
            if text:
                return text
        except Exception as exc:
            log.warning(f"Groq Whisper failed ({exc}); trying fallback")
    if engine == "deepgram" or (lang == "en" and settings.deepgram_api_key):
        try:
            return _deepgram(audio, lang if lang != "auto" else hint, mimetype)
        except Exception as exc:
            log.warning(f"Deepgram failed ({exc}); falling back to local Whisper")
    return _whisper_local(audio, lang if lang != "auto" else hint)


def _groq_transcribe(audio: bytes, language: str, mimetype: str, ui_hint: str) -> str:
    """Auto-detect spoken language; use UI hint for prompt and model only."""
    auto_text = _groq_whisper_once(audio, "auto", mimetype, ui_hint)
    if ui_hint not in ("si", "ta"):
        return auto_text
    locked_text = _groq_whisper_once(audio, ui_hint, mimetype, ui_hint)
    return _pick_transcript(auto_text, locked_text, ui_hint)


def _groq_whisper_once(audio: bytes, language: str, mimetype: str, ui_hint: str) -> str:
    import os

    from groq import Groq

    ext = ".webm" if "webm" in (mimetype or "") else ".wav"
    client = Groq(api_key=settings.groq_api_key)
    with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as f:
        f.write(audio)
        path = f.name
    try:
        whisper_lang = _LANG_MAP.get(language)
        model = (
            _INDIC_WHISPER_MODEL
            if ui_hint in ("si", "ta") or language in ("si", "ta")
            else settings.groq_whisper_model
        )
        prompt = _STT_PROMPTS.get(ui_hint if ui_hint in _STT_PROMPTS else "en")
        with open(path, "rb") as audio_file:
            kwargs: dict = {
                "model": model,
                "file": audio_file,
                "temperature": 0,
                "prompt": prompt,
            }
            if whisper_lang:
                kwargs["language"] = whisper_lang
            result = client.audio.transcriptions.create(**kwargs)
        return (result.text or "").strip()
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def _script_ratios(text: str) -> dict[str, float]:
    chars = [c for c in text if not c.isspace()]
    if not chars:
        return {"si": 0.0, "ta": 0.0, "en": 0.0}
    n = len(chars)
    si = sum(1 for c in chars if "\u0d80" <= c <= "\u0dff") / n
    ta = sum(1 for c in chars if "\u0b80" <= c <= "\u0bff") / n
    en = sum(1 for c in chars if c.isascii() and c.isalpha()) / n
    return {"si": si, "ta": ta, "en": en}


def _word_count(text: str) -> int:
    return len(re.findall(r"\S+", text or ""))


def _pick_transcript(auto_text: str, locked_text: str, hint: str) -> str:
    """Prefer auto-detect for English speech; locked pass for clear Sinhala/Tamil."""
    if not auto_text:
        return locked_text
    if not locked_text:
        return auto_text

    ra, rl = _script_ratios(auto_text), _script_ratios(locked_text)

    if hint == "si":
        # Spoken English with Sinhala UI — auto-detect must win over forced transliteration.
        if ra["en"] > 0.75:
            return auto_text
        if ra["en"] > 0.55 and rl["si"] < 0.55:
            return auto_text
        # Genuine Sinhala speech — prefer the language-locked Whisper pass.
        if rl["si"] >= 0.35 and rl["si"] >= ra["si"]:
            return locked_text
        if rl["si"] > ra["si"] + 0.08:
            return locked_text
        if ra["si"] > rl["si"] + 0.08:
            return auto_text
        return locked_text if _word_count(locked_text) >= _word_count(auto_text) else auto_text

    if hint == "ta":
        if ra["en"] > 0.75:
            return auto_text
        if ra["en"] > 0.55 and rl["ta"] < 0.55:
            return auto_text
        if rl["ta"] >= 0.35 and rl["ta"] >= ra["ta"]:
            return locked_text
        if rl["ta"] > ra["ta"] + 0.08:
            return locked_text
        if ra["ta"] > rl["ta"] + 0.08:
            return auto_text
        return locked_text if _word_count(locked_text) >= _word_count(auto_text) else auto_text

    return auto_text


def _deepgram(audio: bytes, language: str, mimetype: str) -> str:
    from deepgram import DeepgramClient, PrerecordedOptions

    client = DeepgramClient(settings.deepgram_api_key)
    options = PrerecordedOptions(
        model=VOICE_CONFIG.deepgram_model, language=language, smart_format=True
    )
    source = {"buffer": audio, "mimetype": mimetype}
    resp = client.listen.rest.v("1").transcribe_file(source, options)
    return resp.results.channels[0].alternatives[0].transcript


@lru_cache(maxsize=1)
def _load_whisper_model():
    import whisper

    return whisper.load_model(settings.whisper_model)


def _whisper_local(audio: bytes, language: str) -> str:
    try:
        import whisper  # noqa: F401
    except Exception as exc:
        log.warning(f"Local Whisper unavailable: {exc}")
        return ""

    whisper_lang = _LANG_MAP.get(language)
    model_name = "medium" if language in ("si", "ta") else settings.whisper_model
    try:
        import whisper

        model = whisper.load_model(model_name)
    except Exception:
        model = _load_whisper_model()
    with tempfile.NamedTemporaryFile(suffix=".webm", delete=True) as f:
        f.write(audio)
        f.flush()
        try:
            result = model.transcribe(f.name, language=whisper_lang)
            return (result.get("text") or "").strip()
        except Exception as exc:
            log.warning(f"Local Whisper transcribe failed: {exc}")
            return ""
