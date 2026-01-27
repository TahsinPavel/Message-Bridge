from __future__ import annotations

import time
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Callable

from fastapi import HTTPException, Request, status
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger()


@dataclass
class TokenBucket:
    """Token bucket for rate limiting."""

    capacity: int
    tokens: float = field(init=False)
    last_refill: float = field(init=False)
    refill_rate: float  # tokens per second

    def __post_init__(self) -> None:
        self.tokens = float(self.capacity)
        self.last_refill = time.monotonic()

    def consume(self, tokens: int = 1) -> bool:
        """Try to consume tokens. Returns True if successful."""
        now = time.monotonic()
        elapsed = now - self.last_refill

        # Refill tokens based on elapsed time
        self.tokens = min(self.capacity, self.tokens + elapsed * self.refill_rate)
        self.last_refill = now

        if self.tokens >= tokens:
            self.tokens -= tokens
            return True
        return False

    @property
    def retry_after(self) -> int:
        """Seconds until a token is available."""
        if self.tokens >= 1:
            return 0
        tokens_needed = 1 - self.tokens
        return int(tokens_needed / self.refill_rate) + 1


class RateLimiter:
    """In-memory rate limiter with per-key token buckets."""

    def __init__(
        self,
        requests_per_window: int = 100,
        window_seconds: int = 60,
    ) -> None:
        self.requests_per_window = requests_per_window
        self.window_seconds = window_seconds
        self.refill_rate = requests_per_window / window_seconds
        self._buckets: dict[str, TokenBucket] = defaultdict(self._create_bucket)

    def _create_bucket(self) -> TokenBucket:
        return TokenBucket(
            capacity=self.requests_per_window,
            refill_rate=self.refill_rate,
        )

    def is_allowed(self, key: str) -> tuple[bool, int]:
        """Check if request is allowed. Returns (allowed, retry_after)."""
        bucket = self._buckets[key]
        allowed = bucket.consume()
        return allowed, bucket.retry_after

    def cleanup_old_buckets(self, max_age_seconds: int = 3600) -> int:
        """Remove buckets that haven't been used recently."""
        now = time.monotonic()
        to_remove = [
            key
            for key, bucket in self._buckets.items()
            if now - bucket.last_refill > max_age_seconds
        ]
        for key in to_remove:
            del self._buckets[key]
        return len(to_remove)


# Global rate limiter instance
_rate_limiter: RateLimiter | None = None


def get_rate_limiter() -> RateLimiter:
    """Get or create the global rate limiter."""
    global _rate_limiter
    if _rate_limiter is None:
        settings = get_settings()
        _rate_limiter = RateLimiter(
            requests_per_window=settings.rate_limit_requests,
            window_seconds=settings.rate_limit_window_seconds,
        )
    return _rate_limiter


class RateLimitMiddleware(BaseHTTPMiddleware):
    """FastAPI middleware for rate limiting."""

    def __init__(
        self,
        app: Callable,
        key_func: Callable[[Request], str] | None = None,
    ) -> None:
        super().__init__(app)
        self.key_func = key_func or self._default_key_func

    @staticmethod
    def _default_key_func(request: Request) -> str:
        """Default: rate limit by IP address."""
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            return forwarded.split(",")[0].strip()
        return request.client.host if request.client else "unknown"

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # Skip rate limiting for health checks
        if request.url.path in ("/health", "/docs", "/openapi.json"):
            return await call_next(request)

        key = self.key_func(request)
        limiter = get_rate_limiter()
        allowed, retry_after = limiter.is_allowed(key)

        if not allowed:
            logger.warning(f"Rate limit exceeded for {key}")
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded",
                headers={"Retry-After": str(retry_after)},
            )

        response = await call_next(request)
        return response


def rate_limit_by_business(request: Request) -> str:
    """Rate limit key function using business_id from JWT."""
    # Try to get business_id from request state (set by auth)
    business_id = getattr(request.state, "business_id", None)
    if business_id:
        return f"business:{business_id}"

    # Fall back to IP-based limiting
    return RateLimitMiddleware._default_key_func(request)
