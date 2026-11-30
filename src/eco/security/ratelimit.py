"""Thread-safe failure-count limiter (in-memory, per process).

For multi-worker deployments put a shared limiter (reverse proxy or Redis)
in front as well; this class is the application-level backstop.
"""
from __future__ import annotations

import time
from collections import deque
from threading import Lock


class FailureLimiter:
    def __init__(self, max_failures: int = 5, window_seconds: int = 900, max_keys: int = 10_000,
                 clock=time.monotonic):
        if max_failures < 1 or window_seconds < 1 or max_keys < 1:
            raise ValueError("Limiter thresholds must be positive.")
        self.max_failures = max_failures
        self.window = window_seconds
        self.max_keys = max_keys
        self._clock = clock
        self._failures: dict[str, deque[float]] = {}
        self._lock = Lock()

    def _prune_locked(self, key: str) -> deque[float]:
        q = self._failures.get(key)
        if q is None:
            return deque()
        cutoff = self._clock() - self.window
        while q and q[0] <= cutoff:
            q.popleft()
        if not q:
            self._failures.pop(key, None)
            return deque()
        return q

    def is_blocked(self, key: str) -> bool:
        with self._lock:
            return len(self._prune_locked(key)) >= self.max_failures

    def record_failure(self, key: str) -> None:
        with self._lock:
            q = self._prune_locked(key)
            if key not in self._failures and len(self._failures) >= self.max_keys:
                oldest_key = next(iter(self._failures))
                self._failures.pop(oldest_key, None)
            self._failures.setdefault(key, q).append(self._clock())

    def record_attempt(self, key: str) -> None:
        """Count a request attempt even when it is not an authentication failure."""
        self.record_failure(key)

    def reset(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)
