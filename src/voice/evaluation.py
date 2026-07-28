"""Deterministic, language-aware metrics for STT benchmark reports."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable

_PUNCTUATION = re.compile(r"[^\w\s\u0d80-\u0dff\u0b80-\u0bff]", re.UNICODE)


def normalize_reference(text: str) -> str:
    """Normalize formatting while preserving Sinhala/Tamil native scripts."""
    normalized = unicodedata.normalize("NFKC", text or "").casefold()
    normalized = _PUNCTUATION.sub(" ", normalized)
    return " ".join(normalized.split())


def _distance(left: list[str], right: list[str]) -> int:
    previous = list(range(len(right) + 1))
    for i, left_item in enumerate(left, 1):
        current = [i]
        for j, right_item in enumerate(right, 1):
            current.append(min(
                current[-1] + 1,
                previous[j] + 1,
                previous[j - 1] + (left_item != right_item),
            ))
        previous = current
    return previous[-1]


def cer(reference: str, hypothesis: str) -> float:
    ref = list(normalize_reference(reference).replace(" ", ""))
    hyp = list(normalize_reference(hypothesis).replace(" ", ""))
    return _distance(ref, hyp) / max(1, len(ref))


def wer(reference: str, hypothesis: str) -> float:
    ref = normalize_reference(reference).split()
    hyp = normalize_reference(hypothesis).split()
    return _distance(ref, hyp) / max(1, len(ref))


def evaluate_rows(rows: Iterable[dict]) -> dict[str, float | int | None]:
    """Aggregate per-sample predictions into release-gate metrics."""
    rows = list(rows)
    scored = [row for row in rows if row.get("reference_text") is not None]
    non_silence = [row for row in scored if not row.get("expected_silence")]
    silence = [row for row in scored if row.get("expected_silence")]
    cers = [float(row["cer"]) for row in non_silence if row.get("cer") is not None]
    wers = [float(row["wer"]) for row in non_silence if row.get("wer") is not None]
    false_positives = sum(bool(row.get("hypothesis")) for row in silence)
    return {
        "samples": len(rows),
        "scored_samples": len(scored),
        "cer": round(sum(cers) / len(cers), 4) if cers else None,
        "wer": round(sum(wers) / len(wers), 4) if wers else None,
        "silence_samples": len(silence),
        "silence_false_positive_rate": round(false_positives / len(silence), 4) if silence else None,
        "rejection_rate": round(
            sum(bool(row.get("rejected_reason")) for row in rows) / len(rows), 4
        ) if rows else None,
        "confirmation_rate": round(
            sum(bool(row.get("needs_confirmation")) for row in rows) / len(rows), 4
        ) if rows else None,
    }
