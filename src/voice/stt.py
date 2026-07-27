"""Speech-to-text via Groq Whisper API (preferred), Deepgram, or local Whisper.

Groq handles webm/opus from the browser without ffmpeg and supports Sinhala/Tamil.
UI language is a *hint* (prompt + model pick) — spoken language is auto-detected so
English is not forced into Sinhala script when the header shows සිං.
"""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from src.infrastructure.config import settings
from src.infrastructure.log import get_logger
from src.voice.config import VOICE_CONFIG

log = get_logger(__name__)

# PocketSphinx Sinhala model (udayaw/sinhala-speech-recognition). Used for Sinhala
# when present — fetch it with scripts/fetch_sinhala_ps.sh. Falls back to Whisper.
_PS_MODEL_DIR = os.getenv(
    "SINHALA_PS_MODEL_DIR",
    str(Path(__file__).resolve().parents[2] / "models" / "sinhala-ps"),
)

_LANG_MAP = {"si": "si", "ta": "ta", "en": "en", "auto": None}

# Domain vocabulary nudges Whisper toward Sri Lankan gov-service terms. A richer,
# natural-sentence prompt biases Whisper's language model toward the words and
# phrasing citizens actually use, which noticeably reduces garbled Sinhala/Tamil.
_STT_PROMPTS = {
    "si": (
        "මෙය ශ්‍රී ලංකා රාජ්‍ය සේවා පිළිබඳ පුරවැසියෙකුගේ හඬ ප්‍රශ්නයකි. "
        "ජාතික හැඳුනුම්පත, හැඳුනුම්පත නැති වුණා, ගමන් බලපත්‍රය, උපත් සහතිකය, "
        "විවාහ සහතිකය, මරණ සහතිකය, රියදුරු බලපත්‍රය, ග්‍රාම නිලධාරී, "
        "ප්‍රාදේශීය ලේකම් කාර්යාලය, පොලිස් පැමිණිල්ල, අස්වැසුම, විශ්‍රාම වැටුප. "
        "මට මගේ හැඳුනුම්පත සඳහා අයදුම් කරන්නේ කෙසේද?"
    ),
    "ta": (
        "இது இலங்கை அரச சேவைகள் பற்றிய ஒரு குடிமகனின் குரல் வினவல். "
        "தேசிய அடையாள அட்டை, கடவுச்சீட்டு, பிறப்புச் சான்றிதழ், திருமணச் சான்றிதழ், "
        "இறப்புச் சான்றிதழ், ஓட்டுநர் உரிமம், கிராம உத்தியோகத்தர், "
        "பிரதேச செயலகம், பொலிஸ் முறைப்பாடு, அஸ்வெசும, ஓய்வூதியம். "
        "எனது அடையாள அட்டைக்கு நான் எப்படி விண்ணப்பிப்பது?"
    ),
    "en": (
        "Purawasi — Sri Lankan government services. "
        "NIC, national identity card, passport, birth certificate, Grama Niladhari, "
        "Divisional Secretariat, police complaint, Aswesuma, pension, driving licence."
    ),
}

# Full large-v3 is more reliable for Sinhala/Tamil than turbo.
_INDIC_WHISPER_MODEL = "whisper-large-v3"

# Hand-curated, correctly-spelled gov-service terms used to anchor the STT
# correction pass (license-clean — not derived from any external dataset).
_GLOSSARY = {
    "si": (
        "ජාතික හැඳුනුම්පත (NIC), හැඳුනුම්පත නැති වුණා, ගමන් බලපත්‍රය (passport), "
        "උපත් සහතිකය, විවාහ සහතිකය, මරණ සහතිකය, රියදුරු බලපත්‍රය, ග්‍රාම නිලධාරී, "
        "ප්‍රාදේශීය ලේකම් කාර්යාලය, පොලිස් පැමිණිල්ල, අස්වැසුම, විශ්‍රාම වැටුප, "
        "ව්‍යාපාර ලියාපදිංචිය, ඉඩම් ඔප්පුව, අයදුම් කරනවා, ගාස්තුව, ලියකියවිලි"
    ),
    "ta": (
        "தேசிய அடையாள அட்டை (NIC), அடையாள அட்டை தொலைந்தது, கடவுச்சீட்டு (passport), "
        "பிறப்புச் சான்றிதழ், திருமணச் சான்றிதழ், இறப்புச் சான்றிதழ், ஓட்டுநர் உரிமம், "
        "கிராம உத்தியோகத்தர், பிரதேச செயலகம், பொலிஸ் முறைப்பாடு, அஸ்வெசும, ஓய்வூதியம், "
        "வணிகப் பதிவு, காணி உறுதி, விண்ணப்பிக்கிறேன், கட்டணம், ஆவணங்கள்"
    ),
}


def pick_engine(language: str) -> str:
    if settings.groq_api_key:
        return "groq"
    if language == "en" and settings.deepgram_api_key:
        return "deepgram"
    return "whisper"


# ── Fine-tuned Sinhala Whisper (primary Sinhala engine) ───────────────────────
# Base Whisper (incl. Groq large-v3) transcribes Sinhala very poorly — even a clear
# sentence comes out as phonetic garbage. A Sinhala fine-tuned Whisper-small is
# dramatically better, so it's the default Sinhala engine (Groq Whisper stays as a
# fallback). The model (~1 GB) downloads from HuggingFace on first use and caches.
_SI_HF_MODEL = os.getenv("SINHALA_HF_MODEL", "Lingalingeswaran/whisper-small-sinhala")


@dataclass(frozen=True)
class AudioQuality:
    """Cheap, model-independent diagnostics for an uploaded speech clip."""

    speech_ratio: float | None = None
    rms: float | None = None
    snr_db: float | None = None
    clipped: bool | None = None
    duration_ms: float | None = None


@dataclass(frozen=True)
class STTResult:
    """Safe STT boundary returned to the API and browser.

    ``confidence`` is optional by design. Engines that do not expose calibrated
    confidence must not be represented as if a heuristic were a probability;
    ``quality_score`` is the separate safety signal used for confirmation.
    """

    text: str = ""
    normalized_text: str = ""
    requested_language: str = "auto"
    detected_language: str = "unknown"
    confidence: float | None = None
    quality_score: float = 0.0
    engine: str = "none"
    model_version: str = ""
    alternatives: list[str] = field(default_factory=list)
    audio_quality: AudioQuality = field(default_factory=AudioQuality)
    needs_confirmation: bool = False
    rejected_reason: str | None = None
    latency_ms: float = 0.0

    def as_dict(self) -> dict:
        return {
            "text": self.text,
            "normalized_transcript": self.normalized_text,
            "requested_language": self.requested_language,
            "detected_language": self.detected_language,
            "confidence": self.confidence,
            "quality_score": round(self.quality_score, 3),
            "engine": self.engine,
            "model_version": self.model_version,
            "alternatives": self.alternatives,
            "audio_quality": {
                "speech_ratio": self.audio_quality.speech_ratio,
                "rms": self.audio_quality.rms,
                "snr_db": self.audio_quality.snr_db,
                "clipped": self.audio_quality.clipped,
                "duration_ms": self.audio_quality.duration_ms,
            },
            "needs_confirmation": self.needs_confirmation,
            "rejected_reason": self.rejected_reason,
            "latency_ms": round(self.latency_ms, 1),
        }


def _audio_quality(audio: bytes) -> AudioQuality:
    """Decode to PCM and compute safe quality signals without a model call."""
    pcm = _to_pcm16k(audio)
    if len(pcm) < 2:
        return AudioQuality()
    try:
        import array
        import math

        samples = array.array("h")
        samples.frombytes(pcm[: len(pcm) - (len(pcm) % 2)])
        if not samples:
            return AudioQuality()
        vals = [sample / 32768.0 for sample in samples]
        abs_vals = [abs(v) for v in vals]
        rms = math.sqrt(sum(v * v for v in vals) / len(vals))
        frame = 320  # 20 ms at 16 kHz
        energies = [
            math.sqrt(sum(v * v for v in vals[i : i + frame]) / len(vals[i : i + frame]))
            for i in range(0, len(vals), frame)
            if vals[i : i + frame]
        ]
        threshold = max(0.012, rms * 0.35)
        voiced = [e for e in energies if e > threshold]
        speech_ratio = len(voiced) / len(energies) if energies else 0.0
        noise = [e for e in energies if e <= threshold]
        noise_rms = sum(noise) / len(noise) if noise else max(rms * 0.05, 1e-6)
        signal_rms = sum(voiced) / len(voiced) if voiced else rms
        snr_db = 20 * math.log10(max(signal_rms, 1e-6) / max(noise_rms, 1e-6))
        return AudioQuality(
            speech_ratio=round(speech_ratio, 4),
            rms=round(rms, 6),
            snr_db=round(snr_db, 2),
            clipped=sum(1 for v in abs_vals if v >= 0.999) / len(abs_vals) > 0.01,
            duration_ms=round(len(vals) / 16, 1),
        )
    except Exception as exc:  # pragma: no cover
        log.debug(f"Audio quality analysis skipped: {exc}")
        return AudioQuality()


def _detected_language(text: str, requested: str) -> str:
    ratios = _script_ratios(text)
    if ratios["si"] >= 0.25 and ratios["si"] >= ratios["ta"]:
        return "si"
    if ratios["ta"] >= 0.25 and ratios["ta"] > ratios["si"]:
        return "ta"
    if ratios["en"] >= 0.35:
        return "en"
    return requested if requested in {"si", "ta", "en"} else "unknown"


def transcript_quality(text: str, hint: str, quality: AudioQuality) -> float:
    """Return a safety score, not a model probability.

    The score intentionally penalizes empty/looping output and obvious mismatch
    with a native-script hint, while allowing code-switched English service terms.
    """
    t = (text or "").strip()
    if not t:
        return 0.0
    score = 0.72
    if len(t) > VOICE_CONFIG.stt_max_transcript_chars:
        score -= 0.35
    if _collapse_repeats(t) != t:
        score -= 0.25
    ratios = _script_ratios(t)
    if hint == "si" and ratios["si"] < 0.12 and ratios["en"] < 0.65:
        score -= 0.18
    if hint == "ta" and ratios["ta"] < 0.12 and ratios["en"] < 0.65:
        score -= 0.18
    if quality.speech_ratio is not None:
        if quality.speech_ratio < VOICE_CONFIG.stt_min_speech_ratio:
            score -= 0.55
        elif quality.speech_ratio < 0.18:
            score -= 0.12
    if quality.clipped:
        score -= 0.08
    if quality.snr_db is not None and quality.snr_db < 3:
        score -= 0.12
    return max(0.0, min(1.0, score))


@lru_cache(maxsize=1)
def _hf_si_pipe():
    try:
        import torch
        from transformers import pipeline

        use_cuda = torch.cuda.is_available()
        if use_cuda:
            device, dtype, where = 0, torch.float16, f"GPU ({torch.cuda.get_device_name(0)}, fp16)"
        else:
            # CPU: use all cores for the least-bad latency until a GPU is available.
            try:
                torch.set_num_threads(max(1, (os.cpu_count() or 4)))
            except Exception:
                pass
            device, dtype, where = -1, torch.float32, "CPU"
        log.info(f"Loading fine-tuned Sinhala ASR model {_SI_HF_MODEL} on {where}")
        return pipeline(
            "automatic-speech-recognition",
            model=_SI_HF_MODEL,
            device=device,
            torch_dtype=dtype,
        )
    except Exception as exc:  # pragma: no cover
        log.warning(f"Fine-tuned Sinhala model unavailable ({exc}); using Whisper")
        return None


def _trim_silence(arr, sr: int = 16000, thresh: float = 0.012, pad: float = 0.1):
    """Trim leading/trailing silence — Whisper hallucinates text over silence."""
    import numpy as np

    win = int(sr * 0.02)
    if arr.size < win * 2:
        return arr
    frames = arr[: arr.size // win * win].reshape(-1, win)
    energy = np.sqrt((frames**2).mean(axis=1))
    voiced = np.where(energy > thresh)[0]
    if voiced.size == 0:
        return arr
    start = max(0, voiced[0] * win - int(sr * pad))
    end = min(arr.size, (voiced[-1] + 1) * win + int(sr * pad))
    return arr[start:end]


def _collapse_repeats(text: str) -> str:
    """Collapse immediate word / phrase repetitions (Whisper's loop hallucination)."""
    words = (text or "").split()
    out: list[str] = []
    for w in words:
        out.append(w)
        for k in (1, 2, 3, 4):
            if len(out) >= 2 * k and out[-k:] == out[-2 * k : -k]:
                del out[-k:]
                break
    return " ".join(out)


def _finetuned_si(audio: bytes) -> str:
    pipe = _hf_si_pipe()
    if pipe is None:
        return ""
    pcm = _to_pcm16k(audio)
    if len(pcm) < 3200:  # < 0.1s
        return ""
    try:
        import numpy as np

        arr = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
        arr = _trim_silence(arr)
        if arr.size < 1600:  # < 0.1s of actual speech
            return ""
        result = pipe(
            {"array": arr, "sampling_rate": 16000},
            generate_kwargs={
                "language": "sinhalese",
                "task": "transcribe",
                # Anti-hallucination: forbid 3-gram loops and penalize repetition
                # so it can't spiral into "ගාල්ලෙන් ගාල්ලෙන් …".
                "no_repeat_ngram_size": 3,
                "repetition_penalty": 1.3,
                "temperature": 0.0,
            },
        )
        return _collapse_repeats((result.get("text") or "").strip())
    except Exception as exc:  # pragma: no cover
        log.warning(f"Fine-tuned Sinhala STT failed: {exc}")
        return ""


# ── PocketSphinx Sinhala STT (opt-in; udayaw/sinhala-speech-recognition) ───────


@lru_cache(maxsize=1)
def _ps_decoder():
    """Load the Sinhala PocketSphinx decoder once, or None if unavailable."""
    try:
        from pocketsphinx import Config, Decoder

        d = Path(_PS_MODEL_DIR)
        hmm, lm, dic = d / "sinhala.ci_cont", d / "sinhala.lm", d / "sinhala.dic"
        if not (hmm.exists() and lm.exists() and dic.exists()):
            return None
        log.info(f"Sinhala PocketSphinx model loaded from {d}")
        return Decoder(Config(hmm=str(hmm), lm=str(lm), dict=str(dic)))
    except Exception as exc:  # pragma: no cover
        log.debug(f"PocketSphinx Sinhala unavailable: {exc}")
        return None


def _to_pcm16k(audio: bytes) -> bytes:
    """Decode any container (webm/opus, wav, …) to 16 kHz mono 16-bit PCM via ffmpeg."""
    try:
        proc = subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", "pipe:0",
             "-ar", "16000", "-ac", "1", "-f", "s16le", "pipe:1"],
            input=audio, capture_output=True, timeout=20,
        )
        return proc.stdout or b""
    except Exception as exc:  # pragma: no cover
        log.debug(f"ffmpeg PCM conversion failed: {exc}")
        return b""


def _pocketsphinx_si(audio: bytes) -> str:
    dec = _ps_decoder()
    if dec is None:
        return ""
    pcm = _to_pcm16k(audio)
    if len(pcm) < 3200:  # < 0.1s of audio
        return ""
    try:
        dec.start_utt()
        dec.process_raw(pcm, False, True)
        dec.end_utt()
        hyp = dec.hyp()
        return (hyp.hypstr if hyp else "").strip()
    except Exception as exc:  # pragma: no cover
        log.debug(f"PocketSphinx decode failed: {exc}")
        return ""


def transcribe(
    audio: bytes,
    language: str = "auto",
    mimetype: str = "audio/webm",
    ui_hint: str = "en",
) -> str:
    return transcribe_detailed(audio, language, mimetype, ui_hint).text


def transcribe_detailed(
    audio: bytes,
    language: str = "auto",
    mimetype: str = "audio/webm",
    ui_hint: str = "en",
) -> STTResult:
    """Transcribe with safety metadata and explicit uncertainty.

    The legacy ``transcribe`` function above remains a text-only compatibility
    wrapper. New API callers should use this boundary so low-quality output does
    not silently become a citizen query.
    """
    started = time.perf_counter()
    hint = ui_hint if ui_hint in _STT_PROMPTS else "en"
    requested = language if language in _LANG_MAP else "auto"
    if not audio or len(audio) < VOICE_CONFIG.stt_min_audio_bytes:
        return STTResult(
            requested_language=requested,
            rejected_reason="audio_too_short",
            needs_confirmation=True,
            latency_ms=(time.perf_counter() - started) * 1000,
        )

    quality = _audio_quality(audio)
    if quality.speech_ratio is not None and quality.speech_ratio < VOICE_CONFIG.stt_min_speech_ratio:
        return STTResult(
            requested_language=requested,
            audio_quality=quality,
            rejected_reason="no_speech_detected",
            needs_confirmation=True,
            latency_ms=(time.perf_counter() - started) * 1000,
        )
    if quality.duration_ms is not None and quality.duration_ms > VOICE_CONFIG.stt_max_audio_ms:
        return STTResult(
            requested_language=requested,
            audio_quality=quality,
            rejected_reason="audio_too_long",
            needs_confirmation=True,
            latency_ms=(time.perf_counter() - started) * 1000,
        )

    engine = "none"
    model_version = ""
    text = ""
    # Sinhala engine selection (SINHALA_STT_ENGINE): auto (default) → fine-tuned
    # Whisper, then Groq Whisper fallback; "pocketsphinx" → PocketSphinx first;
    # "whisper" → skip both and use Groq/local Whisper only.
    if hint == "si":
        pref = os.getenv("SINHALA_STT_ENGINE", "auto")
        if pref in ("auto", "finetuned"):
            text = _finetuned_si(audio)
            if text:
                engine = "hf-sinhala-whisper"
                model_version = _SI_HF_MODEL
        if not text and pref == "pocketsphinx":
            text = _pocketsphinx_si(audio)
            if text:
                engine = "pocketsphinx-sinhala"
                model_version = "local-sinhala-ps"

    # A non-empty fine-tuned/PocketSphinx result is not automatically safe: a
    # hallucinated or wrong-script transcript must give the fallback engine a
    # chance before it reaches the citizen workflow.
    if text and transcript_quality(text, hint, quality) < VOICE_CONFIG.stt_min_transcript_quality:
        log.info("Rejecting low-quality Sinhala candidate; trying fallback STT engine")
        text = ""

    lang = requested
    if not text:
        engine = pick_engine(lang)
        if engine == "groq":
            try:
                text = _groq_transcribe(audio, lang, mimetype, hint)
                model_version = _INDIC_WHISPER_MODEL if hint in ("si", "ta") else settings.groq_whisper_model
            except Exception as exc:
                log.warning(f"Groq Whisper failed ({exc}); trying fallback")
        if not text and (engine == "deepgram" or (lang == "en" and settings.deepgram_api_key)):
            try:
                text = _deepgram(audio, lang if lang != "auto" else hint, mimetype)
                model_version = VOICE_CONFIG.deepgram_model
            except Exception as exc:
                log.warning(f"Deepgram failed ({exc}); falling back to local Whisper")
        if not text:
            text = _whisper_local(audio, lang if lang != "auto" else hint)
            engine = "local-whisper"
            model_version = settings.whisper_model

    text = _correct_transcript(text, hint)
    score = transcript_quality(text, hint, quality)
    rejected = "transcription_failed" if not text else None
    needs_confirmation = bool(text) and score < VOICE_CONFIG.stt_min_transcript_quality
    if not text:
        needs_confirmation = True
    return STTResult(
        text=text,
        normalized_text=text,
        requested_language=requested,
        detected_language=_detected_language(text, requested),
        quality_score=score,
        engine=engine,
        model_version=model_version,
        audio_quality=quality,
        needs_confirmation=needs_confirmation,
        rejected_reason=rejected,
        latency_ms=(time.perf_counter() - started) * 1000,
    )


def _legacy_transcribe(
    audio: bytes,
    language: str = "auto",
    mimetype: str = "audio/webm",
    ui_hint: str = "en",
) -> str:
    """Old implementation retained here for reference during rollout."""
    if not audio or len(audio) < 200:
        return ""
    hint = ui_hint if ui_hint in _STT_PROMPTS else "en"
    lang = language if language in _LANG_MAP else "auto"

    # Sinhala engine selection (SINHALA_STT_ENGINE): auto (default) → fine-tuned
    # Whisper, then Groq Whisper fallback; "pocketsphinx" → PocketSphinx first;
    # "whisper" → skip both and use Groq/local Whisper only.
    if hint == "si":
        pref = os.getenv("SINHALA_STT_ENGINE", "auto")
        if pref in ("auto", "finetuned"):
            ft = _finetuned_si(audio)
            if ft:
                log.info("Sinhala STT via fine-tuned Whisper")
                return _correct_transcript(ft, "si")
        if pref == "pocketsphinx":
            ps = _pocketsphinx_si(audio)
            if ps:
                log.info("Sinhala STT via PocketSphinx")
                return _correct_transcript(ps, "si")

    engine = pick_engine(lang)
    text = ""
    if engine == "groq":
        try:
            text = _groq_transcribe(audio, lang, mimetype, hint)
        except Exception as exc:
            log.warning(f"Groq Whisper failed ({exc}); trying fallback")
    if not text and (engine == "deepgram" or (lang == "en" and settings.deepgram_api_key)):
        try:
            text = _deepgram(audio, lang if lang != "auto" else hint, mimetype)
        except Exception as exc:
            log.warning(f"Deepgram failed ({exc}); falling back to local Whisper")
    if not text:
        text = _whisper_local(audio, lang if lang != "auto" else hint)
    # Whisper transcribes Sinhala/Tamil phonetically and often garbles real words.
    # A quick LLM clean-up pass turns that into a coherent query in the same script.
    return _correct_transcript(text, hint)


def _correct_transcript(text: str, hint: str) -> str:
    """Conservatively fix ASR errors in a Sinhala/Tamil transcript with the fast LLM.

    Fail-safe: returns the original on any error, on English, on very short input,
    or if the model's output drifts too far in length (a sign it hallucinated rather
    than corrected). Never adds information or answers the question."""
    import os

    # Default OFF: the correction can over-eagerly swap words for similar domain
    # terms (e.g. "මෝටර් රථ දෙපාර්තමේන්තුව" → "රියදුරු බලපත්‍රය"), which is itself a
    # hallucination. The de-hallucinated raw model output is preferred; opt in with
    # STT_LLM_CORRECTION=1 for a strictly conservative spelling-only pass.
    if os.getenv("STT_LLM_CORRECTION", "0") != "1":
        return text
    t = (text or "").strip()
    if hint not in ("si", "ta") or _word_count(t) < 2 or len(t) > 600:
        return t
    ratios = _script_ratios(t)
    if ratios.get(hint, 0.0) < 0.3:  # mostly not in the target script — leave it
        return t
    lang_name = "Sinhala" if hint == "si" else "Tamil"
    prompt = (
        f"Fix ONLY obvious spelling and word-boundary errors in this {lang_name} "
        f"speech-to-text transcript. Do NOT replace any word with a different word, do "
        f"answer it. Keep the exact same meaning and word order. If unsure, leave it as "
        f"is. Output ONLY the {lang_name} text.\n\nTranscript: {t}\n\nFixed:"
    )
    try:
        from langchain_core.messages import HumanMessage

        from src.infrastructure.llm.provider import get_fast_chat_llm

        out = (get_fast_chat_llm().invoke([HumanMessage(content=prompt)]).content or "").strip()
        # Allow the correction to SHORTEN (it legitimately removes repetition), but
        # reject runaway growth (a sign it hallucinated rather than corrected).
        if out and 0.2 * len(t) <= len(out) <= 1.8 * len(t):
            return _collapse_repeats(out)
    except Exception as exc:  # pragma: no cover
        log.debug(f"STT correction skipped: {exc}")
    return t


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
