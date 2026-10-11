"""
Token-bucket rate limiter for LLM API calls (R15.1).
Thread-safe, synchronous.
"""

import logging
import threading
import time

logger = logging.getLogger(__name__)


class TokenBucketLimiter:
    """
    A token bucket rate limiter.
    capacity = max burst size (= rpm_limit)
    rate = tokens added per second (= rpm_limit / 60)
    """

    def __init__(self, rpm_limit: int) -> None:
        self._capacity = float(rpm_limit)
        self._rate = rpm_limit / 60.0
        self._tokens = float(rpm_limit)
        self._last_refill = time.monotonic()
        self._lock = threading.Lock()

    def _refill(self) -> None:
        now = time.monotonic()
        elapsed = now - self._last_refill
        added = elapsed * self._rate
        self._tokens = min(self._capacity, self._tokens + added)
        self._last_refill = now

    def acquire(self) -> None:
        """Block until a token is available."""
        while True:
            with self._lock:
                self._refill()
                if self._tokens >= 1.0:
                    self._tokens -= 1.0
                    return
                wait_time = (1.0 - self._tokens) / self._rate
            logger.debug("Rate limiter: waiting %.2fs for token", wait_time)
            time.sleep(wait_time)


_limiter: TokenBucketLimiter | None = None
_limiter_lock = threading.Lock()


def get_limiter() -> TokenBucketLimiter:
    global _limiter
    with _limiter_lock:
        if _limiter is None:
            from app.config import get_settings
            _limiter = TokenBucketLimiter(get_settings().llm_rpm_limit)
    return _limiter
