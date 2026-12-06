"""Sliding-window in-memory rate limiter for authentication protection."""

from __future__ import annotations

import threading
import time
from collections import deque


class LoginRateLimiter:
    """Thread-safe sliding-window failed-login rate limiter."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._attempts: dict[str, deque[float]] = {}

    def _prune(self, bucket: deque[float], now: float, window_seconds: int) -> None:
        cutoff = now - window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

    def check_blocked(
        self,
        key: str,
        *,
        max_attempts: int,
        window_seconds: int,
    ) -> tuple[bool, int]:
        """Return (is_blocked, retry_after_seconds) for a rate-limit key."""
        now = time.monotonic()
        with self._lock:
            bucket = self._attempts.get(key)
            if not bucket:
                return False, 0
            self._prune(bucket, now, window_seconds)
            if len(bucket) >= max_attempts:
                retry_after = max(int(window_seconds - (now - bucket[0])) + 1, 1)
                return True, retry_after
            return False, 0

    def record_failure(self, key: str, *, window_seconds: int) -> None:
        """Record an event attempt timestamp inside the sliding window."""
        now = time.monotonic()
        with self._lock:
            bucket = self._attempts.setdefault(key, deque())
            self._prune(bucket, now, window_seconds)
            bucket.append(now)

    def record_hit(self, key: str, *, window_seconds: int) -> None:
        """Alias for recording a rate-limited operation hit."""
        self.record_failure(key, window_seconds=window_seconds)

    def reset_key(self, key: str) -> None:
        """Clear failed attempts on successful authentication."""
        with self._lock:
            self._attempts.pop(key, None)

    def clear_all(self) -> None:
        """Clear all tracked buckets (used by automated test fixtures)."""
        with self._lock:
            self._attempts.clear()


login_rate_limiter = LoginRateLimiter()
call_rate_limiter = LoginRateLimiter()
