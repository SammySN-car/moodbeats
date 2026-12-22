import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

from config import settings


class SlidingWindowLimiter:
    """In-process sliding-window limiter keyed by client IP.

    State lives in this process only: with several workers each one counts separately, which
    still bounds password guessing per worker without needing a shared store."""

    def __init__(self, max_requests: int, window_seconds: float):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, key: str) -> float | None:
        """Record one request. Returns None if allowed, else seconds until the next one is."""
        now = time.monotonic()
        with self._lock:
            hits = self._hits[key]
            while hits and now - hits[0] >= self.window_seconds:
                hits.popleft()
            if len(hits) >= self.max_requests:
                return self.window_seconds - (now - hits[0])
            hits.append(now)
            return None

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


auth_limiter = SlidingWindowLimiter(settings.AUTH_RATE_LIMIT, settings.AUTH_RATE_WINDOW_SECONDS)


def limit_auth_attempts(request: Request) -> None:
    client = request.client.host if request.client else "unknown"
    retry_after = auth_limiter.hit(f"{request.url.path}:{client}")
    if retry_after is not None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many attempts. Try again shortly.",
            headers={"Retry-After": str(max(1, int(retry_after + 0.999)))},
        )
