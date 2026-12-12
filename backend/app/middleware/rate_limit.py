"""
Redis sliding-window rate limiter.

Each client (identified by IP address or X-Forwarded-For) is limited to
RATE_LIMIT_PER_MINUTE requests in any rolling 60-second window.

Algorithm — sorted-set sliding window:
  1. Remove all entries older than (now - 60 s).
  2. Count remaining entries.
  3. If count >= limit → 429.
  4. Otherwise add current timestamp and proceed.

Returns X-RateLimit-Limit and X-RateLimit-Remaining headers on every response
so clients can self-throttle.
"""
import time

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from ..core.config import get_settings
from ..core.redis import get_redis


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, redis_client=None, limit: int | None = None) -> None:
        super().__init__(app)
        self._redis = redis_client or get_redis()
        # Allow tests to inject a low limit without touching @lru_cache settings.
        self._limit_override = limit

    async def dispatch(self, request: Request, call_next) -> Response:
        limit = self._limit_override or get_settings().rate_limit_per_minute
        window_secs = 60

        client_ip: str = (
            request.headers.get("X-Forwarded-For")
            or (request.client.host if request.client else "unknown")
        )
        key = f"rl:{client_ip}"
        now = int(time.time())
        cutoff = now - window_secs

        # Atomic sliding-window bookkeeping
        self._redis.zremrangebyscore(key, 0, cutoff)
        count = self._redis.zcard(key)

        if count >= limit:
            request_id = getattr(request.state, "request_id", "unknown")
            return JSONResponse(
                status_code=429,
                content={
                    "detail": "Rate limit exceeded. Try again shortly.",
                    "request_id": request_id,
                },
                headers={
                    "X-RateLimit-Limit": str(limit),
                    "X-RateLimit-Remaining": "0",
                    "Retry-After": str(window_secs),
                },
            )

        # Use (timestamp, request object id) as a unique member so concurrent
        # requests in the same second don't overwrite each other.
        self._redis.zadd(key, {f"{now}:{id(request)}": now})
        self._redis.expire(key, window_secs)

        response = await call_next(request)
        remaining = max(0, limit - count - 1)
        response.headers["X-RateLimit-Limit"] = str(limit)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        return response
