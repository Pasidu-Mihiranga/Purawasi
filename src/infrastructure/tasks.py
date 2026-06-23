"""Fire-and-forget background tasks with a strong reference.

`asyncio.create_task` only keeps a *weak* reference to the task, so a task whose
handle isn't stored can be garbage-collected mid-flight — silently dropping the
work (memory distillation, telemetry persistence, autotitling). `spawn` keeps the
handle in a module-level set until the task finishes, and logs failures.
"""

from __future__ import annotations

import asyncio
from collections.abc import Coroutine
from typing import Any

from src.infrastructure.log import get_logger

log = get_logger(__name__)

_BACKGROUND: set[asyncio.Task] = set()


def spawn(coro: Coroutine[Any, Any, Any], *, name: str | None = None) -> asyncio.Task | None:
    """Schedule a coroutine on the running loop, retaining a strong reference.

    Returns the Task, or None if there is no running loop (caller is sync).
    """
    try:
        task = asyncio.get_running_loop().create_task(coro, name=name)
    except RuntimeError:
        coro.close()
        return None

    _BACKGROUND.add(task)

    def _done(t: asyncio.Task) -> None:
        _BACKGROUND.discard(t)
        if not t.cancelled():
            exc = t.exception()
            if exc is not None:
                log.warning(f"background task {t.get_name()} failed: {exc!r}")

    task.add_done_callback(_done)
    return task
