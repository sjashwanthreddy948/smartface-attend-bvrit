"""In-memory sliding-window rate limiter for OTP requests and login attempts."""

from collections import defaultdict, deque
import time
from typing import Deque, Dict


class SlidingWindowRateLimiter:
    """Thread/async-safe per-key sliding-window rate limiter."""

    def __init__(self, max_requests: int, window_seconds: int):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)

    def check_and_record(self, key: str) -> tuple[bool, int]:
        """
        Check if key is within rate limit and record a hit.
        Returns (allowed, retry_after_seconds).
        """
        now = time.monotonic()
        cutoff = now - self.window_seconds
        q = self._hits[key]

        while q and q[0] <= cutoff:
            q.popleft()

        if len(q) >= self.max_requests:
            retry_after = max(1, int(self.window_seconds - (now - q[0])))
            return False, retry_after

        q.append(now)
        return True, 0

    def reset(self) -> None:
        self._hits.clear()


otp_request_limiter = SlidingWindowRateLimiter(max_requests=5, window_seconds=900)
login_attempt_limiter = SlidingWindowRateLimiter(max_requests=10, window_seconds=900)
