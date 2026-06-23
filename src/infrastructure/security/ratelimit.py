"""In-process rate limiting (no external dependency).

A sliding-window counter keyed by an arbitrary string (IP, username, …). This is
per-process — adequate for a single API instance and for throttling brute-force
and cost-DoS. For a multi-instance deployment, back it with Redis instead.
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque


class RateLimiter:
    def __init__(self, max_events: int, per_seconds: float) -> None:
        self.max_events = max_events
        self.per_seconds = per_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str) -> tuple[bool, float]:
        """Return (allowed, retry_after_seconds)."""
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            cutoff = now - self.per_seconds
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= self.max_events:
                return False, max(0.0, q[0] + self.per_seconds - now)
            q.append(now)
            return True, 0.0
