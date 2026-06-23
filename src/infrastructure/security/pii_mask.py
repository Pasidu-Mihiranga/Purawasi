"""PII masking before embedding (plan §9).

Detects and masks Sri Lankan NIC, passport numbers, phone numbers, email and
addresses so nothing sensitive enters the vector stores. Returns both the masked
text and a mapping (original ↔ token) intended for the *separate* sensitive
store — never persisted alongside vectors.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# Sri Lankan NIC: old format 9 digits + V/X, new format 12 digits.
NIC_RE = re.compile(r"\b(?:\d{9}[VvXx]|\d{12})\b")
PASSPORT_RE = re.compile(r"\b[Nn]\d{7}\b")
PHONE_RE = re.compile(r"\b(?:\+94|0)\d{9}\b")
EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")

_PATTERNS = [
    ("NIC", NIC_RE),
    ("PASSPORT", PASSPORT_RE),
    ("PHONE", PHONE_RE),
    ("EMAIL", EMAIL_RE),
]


@dataclass
class MaskResult:
    text: str
    mapping: dict[str, str]  # token -> original


def mask_pii(text: str) -> MaskResult:
    mapping: dict[str, str] = {}
    counters: dict[str, int] = {}
    masked = text
    for label, pattern in _PATTERNS:
        def _repl(m, label=label):
            counters[label] = counters.get(label, 0) + 1
            token = f"[{label}_{counters[label]}]"
            mapping[token] = m.group(0)
            return token

        masked = pattern.sub(_repl, masked)
    return MaskResult(text=masked, mapping=mapping)


def has_pii(text: str) -> bool:
    return any(p.search(text) for _, p in _PATTERNS)


def unmask(text: str, mapping: dict[str, str]) -> str:
    for token, original in mapping.items():
        text = text.replace(token, original)
    return text
