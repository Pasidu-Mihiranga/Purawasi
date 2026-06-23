"""Langfuse observability with a version-tolerant shim (plan §15).

If Langfuse is not installed or not configured, ``observe`` becomes a no-op
decorator so the codebase runs unchanged without tracing.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import wraps
from typing import Any

from src.infrastructure.config import settings
from src.infrastructure.log import get_logger

log = get_logger(__name__)

_langfuse_observe = None


def _load_observe() -> Callable | None:
    global _langfuse_observe
    if _langfuse_observe is not None:
        return _langfuse_observe
    if not (settings.langfuse_public_key and settings.langfuse_secret_key):
        return None
    try:
        from langfuse.decorators import observe as lf_observe  # Langfuse v2

        _langfuse_observe = lf_observe
        return lf_observe
    except Exception:
        try:
            from langfuse import observe as lf_observe  # Langfuse v3/v4

            _langfuse_observe = lf_observe
            return lf_observe
        except Exception as exc:  # pragma: no cover
            log.debug(f"Langfuse observe unavailable: {exc}")
            return None


def observe(name: str | None = None, **observe_kwargs: Any) -> Callable:
    """Decorator that traces a function with Langfuse when configured."""

    def decorator(fn: Callable) -> Callable:
        real = _load_observe()
        if real is None:
            return fn
        try:
            return real(name=name, **observe_kwargs)(fn) if name else real(**observe_kwargs)(fn)
        except Exception:
            @wraps(fn)
            def wrapper(*args, **kwargs):
                return fn(*args, **kwargs)

            return wrapper

    return decorator
