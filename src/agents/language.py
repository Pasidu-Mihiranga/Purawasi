"""Language detection + retrieval-query translation (plan §6, plan-improvements W5).

Detects Sinhala / Tamil scripts, **Singlish** (romanized Sinhala) and **Tanglish**
(romanized Tamil) from Latin text, and English. Non-English queries are translated
to English for KB retrieval; the final answer is produced in the citizen's
language/style (Singlish → reply mirrored in Singlish).
"""

from __future__ import annotations

import re

from src.infrastructure.log import get_logger

log = get_logger(__name__)

# Romanized Sinhala (Singlish) markers — Sinhala-only function words / verb
# endings. (No English words here, to avoid misclassifying English sentences.)
_SINGLISH_MARKERS = {
    "mata", "oyata", "oyala", "eyata", "eka", "ekak", "ekata", "eke", "wge", "wage",
    "kohomada", "kohamada", "monawada", "mokakda", "mokada", "kawda", "koheda", "kiyala",
    "karanne", "karanna", "krnna", "ganna", "gnna", "denna", "wenna", "yanna", "enna",
    "puluwan", "puluwanda", "bae", "naha", "nathuwa", "thiyenne", "thiyenawa",
    "vge", "machan", "aiya", "akka", "ayubowan", "issella", "passe", "panthiya", "balapathra",
    "handunumpatha", "sahathikaya", "labaganna", "illanna", "awashya", "aluth", "monawa",
}
# Romanized Tamil (Tanglish) markers (Tamil-only romanized words).
_TANGLISH_MARKERS = {
    "epdi", "eppadi", "enna", "panna", "pannanum", "venum", "irukku", "irukku",
    "kandupidi", "seyya", "vanakkam", "nandri", "ungal", "naan", "neenga", "pannuvathu",
    "edukkanum", "kuduppanga", "evlo", "yaaru", "eppo",
}


def _latin_tokens(text: str) -> list[str]:
    return re.findall(r"[a-z]+", (text or "").lower())


def detect_language(text: str) -> str:
    """Return 'si', 'ta', 'singlish', 'tanglish', or 'en'.

    Script ranges win first; otherwise Latin text is checked for romanized
    Sinhala/Tamil markers before defaulting to English.
    """
    sinhala = sum(1 for ch in text if "\u0d80" <= ch <= "\u0dff")
    tamil = sum(1 for ch in text if "\u0b80" <= ch <= "\u0bff")
    if sinhala and sinhala >= tamil:
        return "si"
    if tamil:
        return "ta"

    tokens = set(_latin_tokens(text))
    if not tokens:
        return "en"
    si_hits = len(tokens & _SINGLISH_MARKERS)
    ta_hits = len(tokens & _TANGLISH_MARKERS)
    # Require at least one strong marker; pick the larger overlap.
    if si_hits and si_hits >= ta_hits:
        return "singlish"
    if ta_hits:
        return "tanglish"
    return "en"


def base_language(language: str) -> str:
    """Collapse Singlish/Tanglish to their base script language (si/ta/en) for
    voice/STT/TTS pipelines that only know si/ta/en."""
    if language == "singlish":
        return "si"
    if language == "tanglish":
        return "ta"
    return language if language in {"si", "ta", "en"} else "en"


_RETRIEVAL_EN = {
    "passport", "nic", "identity", "birth", "certificate", "marriage", "land", "vehicle",
    "registration", "license", "licence", "business", "welfare", "pension", "office",
    "apply", "renew", "divisional", "secretariat", "samurdhi", "aswesuma",
}


def translate_query_to_english(text: str, language: str) -> str:
    """Translate a non-English query to English for KB retrieval (plan §6)."""
    if language == "en":
        return text
    low = (text or "").lower()
    # Romanized / mixed queries that already name a service in English — skip LLM.
    if sum(1 for w in _RETRIEVAL_EN if w in low) >= 1 and len(low.split()) <= 24:
        return text
    if language in {"singlish", "tanglish"}:
        text = (
            "The following is a romanized Sri Lankan message (Singlish/Tanglish). "
            f"{text}"
        )
    try:
        from langchain_core.messages import HumanMessage

        from src.infrastructure.llm.provider import get_router_llm

        llm = get_router_llm()
        prompt = (
            "Translate the following Sri Lankan citizen question into concise English "
            "suitable for searching government documents. Return ONLY the translation.\n\n"
            f"{text}"
        )
        resp = llm.invoke([HumanMessage(content=prompt)])
        return (resp.content or text).strip()
    except Exception as exc:  # pragma: no cover
        log.debug(f"Query translation unavailable: {exc}")
        return text
