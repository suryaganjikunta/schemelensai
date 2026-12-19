"""Thread-safe in-memory sliding-window rate limiter for auth and protected endpoints."""

from __future__ import annotations

import math
import threading
import time
from collections import deque

from fastapi import Request


class InMemoryRateLimiter:
    """Sliding-window counter keyed by route bucket and caller identifier/IP."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._events: dict[str, deque[float]] = {}

    def check(self, bucket_key: str, *, limit: int, window_seconds: int) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - window_seconds

        with self._lock:
            q = self._events.get(bucket_key)
            if q is None:
                q = deque()
                self._events[bucket_key] = q

            while q and q[0] <= cutoff:
                q.popleft()

            if len(q) >= limit:
                oldest = q[0]
                retry_after = max(1, int(math.ceil(oldest + window_seconds - now)))
                return False, retry_after

            q.append(now)

            # Opportunistic cleanup to keep bucket memory bounded across long runs.
            if len(self._events) > 2048:
                stale_keys = [k for k, events in self._events.items() if not events or events[-1] <= cutoff]
                for stale in stale_keys:
                    del self._events[stale]

            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._events.clear()


def extract_client_ip(request: Request) -> str:
    """Extract client IP safely (uses direct peer unless proxy header is needed)."""
    if request.client and request.client.host:
        return request.client.host
    return "unknown"
