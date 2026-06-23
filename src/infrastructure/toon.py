"""TOON — Token-Oriented Object Notation (plan §5.3).

A compact, human-skimmable serialization for inter-agent payloads that costs
fewer tokens than verbose JSON on the Gemini synthesis call. We keep it
loss-tolerant and reversible enough for node boundaries; full JSON is still used
in Langfuse traces for debugging.

Format example::

    service=passport district=Colombo
    docs[3]: NIC | birth certificate | photos
    fee=3500
"""

from __future__ import annotations

from typing import Any


def _scalar(v: Any) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if v is None:
        return "-"
    return str(v).replace("\n", " ").strip()


def encode(obj: Any, _depth: int = 0) -> str:
    """Encode a dict / list into TOON text."""
    lines: list[str] = []
    if isinstance(obj, dict):
        scalars = []
        for k, v in obj.items():
            if isinstance(v, (dict, list)):
                if isinstance(v, list) and all(not isinstance(i, (dict, list)) for i in v):
                    lines.append(f"{k}[{len(v)}]: " + " | ".join(_scalar(i) for i in v))
                else:
                    lines.append(f"{k}:")
                    nested = encode(v, _depth + 1)
                    lines.extend("  " + ln for ln in nested.splitlines())
            else:
                scalars.append(f"{k}={_scalar(v)}")
        if scalars:
            lines.insert(0, " ".join(scalars))
        return "\n".join(lines)
    if isinstance(obj, list):
        for i, item in enumerate(obj):
            if isinstance(item, (dict, list)):
                lines.append(f"- ")
                nested = encode(item, _depth + 1)
                lines.extend("  " + ln for ln in nested.splitlines())
            else:
                lines.append(f"- {_scalar(item)}")
        return "\n".join(lines)
    return _scalar(obj)


def encode_context(label: str, obj: Any) -> str:
    """Encode a labelled context block for prompt injection."""
    return f"<{label}>\n{encode(obj)}\n</{label}>"
