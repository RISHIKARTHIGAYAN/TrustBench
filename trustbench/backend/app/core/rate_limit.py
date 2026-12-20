"""Lightweight in-memory sliding-window rate limiter for expensive endpoints."""

from collections import defaultdict, deque
import threading
import time

from fastapi import HTTPException, Request


class SlidingWindowRateLimiter:
    """Thread-safe per-client-IP sliding-window rate limiter."""

    def __init__(self, max_requests: int, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, client_key: str) -> None:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            q = self._hits[client_key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= self.max_requests:
                raise HTTPException(
                    status_code=429,
                    detail="Rate limit exceeded. Please wait before retrying.",
                )
            q.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


def get_client_ip(request: Request, *, trust_proxy_headers: bool = False) -> str:
    """Extract client IP. When behind a trusted reverse proxy, use the rightmost X-Forwarded-For entry."""
    if trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            parts = [p.strip() for p in forwarded.split(",") if p.strip()]
            if parts:
                return parts[-1]
    return request.client.host if request.client else "unknown"
