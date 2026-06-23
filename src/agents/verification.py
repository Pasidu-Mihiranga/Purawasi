"""Verification node (plan §5.2, §17) — post-generation cross-check to reduce
hallucination. Flags fees/numbers in the answer that don't appear in the
retrieved context so the UI can surface a "verify with department" caveat."""

from __future__ import annotations

import re

from src.infrastructure.log import get_logger

log = get_logger(__name__)

_NUMBER_RE = re.compile(r"(?:rs\.?\s?)?\b\d{2,6}\b", re.IGNORECASE)


def verify(answer: str, context: str) -> dict:
    """Return {grounded: bool, unsupported_numbers: [...]}."""
    if not answer:
        return {"grounded": True, "unsupported_numbers": []}
    ctx = context.lower()
    answer_numbers = set(_NUMBER_RE.findall(answer.lower()))
    unsupported = [n for n in answer_numbers if n not in ctx]
    grounded = not unsupported and bool(context.strip())
    return {"grounded": grounded, "unsupported_numbers": unsupported}
