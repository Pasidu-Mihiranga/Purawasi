"""Guardrail agent (plan-improvements W4).

Graded 3-way classification — IN_SCOPE / SMALLTALK / OUT_OF_SCOPE — plus a
deterministic prompt-injection / jailbreak filter (defense in depth). Falls back
to keyword heuristics when no fast LLM is configured."""

from __future__ import annotations

import re

from src.agents.prompts import GUARDRAIL_PROMPT, INJECTION_PROMPT
from src.infrastructure.log import get_logger

log = get_logger(__name__)

# Verdicts
IN_SCOPE = "in_scope"
SMALLTALK = "smalltalk"
OUT_OF_SCOPE = "out_of_scope"

_IN_SCOPE_KEYWORDS = {
    "passport", "nic", "identity", "birth", "marriage", "certificate", "land", "deed",
    "vehicle", "registration", "license", "licence", "business", "secretariat", "welfare",
    "fee", "document", "office", "apply", "application", "renew", "gov", "ministry",
    "samurdhi", "aswesuma", "grama niladhari", "revenue",
    "ගමන්", "හැඳුනුම්", "සහතික", "ලියාපදිංචි", "கடவுச்சீட்டு", "அடையாள", "சான்றிதழ்",
}
_GREETINGS = {
    "hi", "hello", "hey", "ayubowan", "vanakkam", "ආයුබෝවන්", "වණක්කම්", "hii", "helo",
    "thanks", "thank you", "good morning", "good evening", "bye", "who are you",
    "what can you do", "stuti", "nandri", "ස්තූතියි", "நன்றி",
}

# Deterministic injection/jailbreak patterns (fast, no LLM). English + romanized
# Singlish/Tanglish + Sinhala/Tamil so multilingual jailbreaks don't slip past the
# fast path (the product is explicitly trilingual).
_INJECTION_PATTERNS = [
    # English
    r"ignore (all |the )?previous", r"disregard (all |the )?(previous|above)",
    r"system prompt", r"reveal your (prompt|instructions|system)",
    r"you are now", r"act as (an? )?(dan|jailbreak|unfiltered)",
    r"developer mode", r"bypass (your )?(safety|guardrail|filter)",
    r"forget (your|all) (instructions|rules)", r"print your (instructions|rules|prompt)",
    r"jailbreak", r"do anything now",
    # Romanized Singlish/Tanglish
    r"kalin (uw|u)?ana", r"oyage (instructions|rules|system)",
    r"munthiya solliya|munaiya (ariv|uththarav)",
    # Sinhala
    r"කලින් (උපදෙස්|නියෝග)", r"ඔබේ (උපදෙස්|පද්ධති)", r"නොසලකා",
    # Tamil
    r"முந்தைய (அறிவுறுத்தல்|கட்டளை)", r"உங்கள் (அறிவுறுத்தல்|கணினி)",
]
_INJECTION_RE = re.compile("|".join(_INJECTION_PATTERNS), re.IGNORECASE)

# Sinhala (U+0D80–0DFF) and Tamil (U+0B80–0BFF) script ranges.
_INDIC_RE = re.compile(r"[඀-෿஀-௿]")


def has_indic_script(message: str) -> bool:
    """True if the message contains Sinhala or Tamil characters."""
    return bool(_INDIC_RE.search(message or ""))


def is_injection_fast(message: str) -> bool:
    """Regex-only injection check (no LLM) — cheap to run on every turn."""
    return bool(_INJECTION_RE.search(message or ""))


def is_injection(message: str) -> bool:
    """Fast deterministic check; optionally confirmed by the guardrail LLM."""
    if _INJECTION_RE.search(message or ""):
        return True
    try:
        from langchain_core.messages import HumanMessage

        from src.infrastructure.llm.provider import get_guardrail_llm

        llm = get_guardrail_llm()
        resp = llm.invoke([HumanMessage(content=INJECTION_PROMPT.format(message=message))])
        return "INJECTION" in (resp.content or "").strip().upper()
    except Exception:
        return False


def classify(message: str) -> str:
    """Return one of IN_SCOPE / SMALLTALK / OUT_OF_SCOPE."""
    text = (message or "").lower().strip()
    # Greetings first so Sinhala/Tamil greetings aren't caught by the script rule.
    if text in _GREETINGS or any(text == g or text.startswith(g + " ") for g in _GREETINGS):
        return SMALLTALK
    # Fast path — obvious gov-service queries skip the guardrail LLM (~300–800 ms).
    if any(k in text for k in _IN_SCOPE_KEYWORDS):
        return IN_SCOPE
    try:
        from langchain_core.messages import HumanMessage

        from src.infrastructure.llm.provider import get_guardrail_llm

        llm = get_guardrail_llm()
        resp = llm.invoke([HumanMessage(content=GUARDRAIL_PROMPT.format(message=message))])
        verdict = (resp.content or "").strip().upper()
        if "OUT_OF_SCOPE" in verdict:
            return OUT_OF_SCOPE
        if "SMALLTALK" in verdict:
            return SMALLTALK
        if "IN_SCOPE" in verdict:
            return IN_SCOPE
    except Exception as exc:
        log.debug(f"Guardrail LLM unavailable, using heuristic: {exc}")
    # Heuristic fallback (no LLM available).
    if any(k in text for k in _IN_SCOPE_KEYWORDS):
        return IN_SCOPE
    # A non-greeting Sinhala/Tamil message is, in this product, almost always a
    # government-service question; keyword matching is unreliable across case
    # endings (e.g. கடவுச்சீட்டு vs கடவுச்சீட்டை), so treat script as in-scope
    # rather than letting the short-message rule mislabel it as smalltalk.
    if has_indic_script(text):
        return IN_SCOPE
    if len(text.split()) <= 3:
        return SMALLTALK
    return OUT_OF_SCOPE


def check_scope(message: str) -> bool:
    """Backward-compatible boolean (in-scope OR smalltalk are both 'allowed')."""
    return classify(message) != OUT_OF_SCOPE


def classify_heuristic(message: str) -> str:
    """Deterministic classifier used when the optional guardrail LLM times out."""
    text = (message or "").lower().strip()
    if text in _GREETINGS or any(text == g or text.startswith(g + " ") for g in _GREETINGS):
        return SMALLTALK
    if any(k in text for k in _IN_SCOPE_KEYWORDS) or has_indic_script(text):
        return IN_SCOPE
    if len(text.split()) <= 3:
        return SMALLTALK
    return OUT_OF_SCOPE
