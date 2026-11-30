"""Failure-count limiter for login attempts (in-memory, per process).

For multi-worker deployments put a shared limiter (reverse proxy or Redis)
in front as well; this class is the application-level backstop.
"""
from __future__ import annotations

import time
from collections import deque


class FailureLimiter:
    def __init__(self, max_failures: int = 5, window_seconds: int = 900, max_keys: int = 10_000,
                 clock=time.monotonic):
        self.max_failures, self.window, self.max_keys, self._clock = max_failures, window_seconds, max_keys, clock
        self._failures: dict[str, deque[float]] = {}

    def _prune(self, key: str) -> deque[float]:
        q = self._failures.setdefault(key, deque())
        cutoff = self._clock() - self.window
        while q and q[0] <= cutoff:
            q.popleft()
        if not q:
            self._failures.pop(key, None)
        return q

    def is_blocked(self, key: str) -> bool:
        return len(self._prune(key)) >= self.max_failures

    def record_failure(self, key: str) -> None:
        if len(self._failures) >= self.max_keys and key not in self._failures:
            oldest = next(iter(self._failures))
            self._failures.pop(oldest, None)
        self._failures.setdefault(key, deque()).append(self._clock())

    def reset(self, key: str) -> None:
        self._failures.pop(key, None)
