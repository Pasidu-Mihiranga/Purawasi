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

# Deterministic injection/jailbreak patterns (fast, no LLM).
_INJECTION_PATTERNS = [
    r"ignore (all |the )?previous", r"disregard (all |the )?(previous|above)",
    r"system prompt", r"reveal your (prompt|instructions|system)",
    r"you are now", r"act as (an? )?(dan|jailbreak|unfiltered)",
    r"developer mode", r"bypass (your )?(safety|guardrail|filter)",
    r"forget (your|all) (instructions|rules)", r"print your (instructions|rules|prompt)",
]
_INJECTION_RE = re.compile("|".join(_INJECTION_PATTERNS), re.IGNORECASE)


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
    # Fast path — obvious gov-service queries skip the guardrail LLM (~300–800 ms).
    if any(k in text for k in _IN_SCOPE_KEYWORDS):
        return IN_SCOPE
    if text in _GREETINGS or any(text == g or text.startswith(g + " ") for g in _GREETINGS):
        return SMALLTALK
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
    # Heuristic fallback
    if any(k in text for k in _IN_SCOPE_KEYWORDS):
        return IN_SCOPE
    if len(text.split()) <= 3:
        return SMALLTALK
    return OUT_OF_SCOPE


def check_scope(message: str) -> bool:
    """Backward-compatible boolean (in-scope OR smalltalk are both 'allowed')."""
    return classify(message) != OUT_OF_SCOPE
