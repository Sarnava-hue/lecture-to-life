import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import HTTPException, Request, status

from app.core.config import settings


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter keyed by scope and client IP."""

    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()
        self._expires: dict[str, float] = {}
        self._next_sweep = 0.0

    def check(self, key: str, max_requests: int, window_seconds: int) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            if now >= self._next_sweep:
                for expired in [scope for scope, deadline in self._expires.items() if deadline <= now]:
                    del self._buckets[expired]
                    del self._expires[expired]
                self._next_sweep = now + 60
            self._expires[key] = now + window_seconds
            bucket = self._buckets[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= max_requests:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    headers={"Retry-After": str(window_seconds)},
                    detail="Too many requests. Please try again shortly.",
                )
            bucket.append(now)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()
            self._expires.clear()


rate_limiter = SlidingWindowRateLimiter()


def enforce_auth_rate_limit(request: Request) -> None:
    """Group unauthenticated activity by address."""
    host = request.client.host if request.client else "unknown"
    enforce_auth_scope(request, f"ip:{host}")


def enforce_auth_scope(request: Request, scope: str) -> None:
    enabled = getattr(
        request.app.state, "rate_limit_enabled", settings.RATE_LIMIT_ENABLED
    )
    if not enabled:
        return

    max_requests = getattr(
        request.app.state,
        "auth_rate_limit_requests",
        settings.AUTH_RATE_LIMIT_REQUESTS,
    )
    window_seconds = getattr(
        request.app.state,
        "auth_rate_limit_window_seconds",
        settings.AUTH_RATE_LIMIT_WINDOW_SECONDS,
    )
    key = f"auth:{request.url.path}:{scope}"
    rate_limiter.check(key, max_requests=max_requests, window_seconds=window_seconds)


def enforce_study_budget(request: Request, user_id: int) -> None:
    if not getattr(request.app.state, "rate_limit_enabled", settings.RATE_LIMIT_ENABLED):
        return
    if settings.CELERY_ENABLED:
        from redis import Redis
        from redis.exceptions import RedisError

        try:
            with Redis.from_url(settings.CELERY_BROKER_URL, socket_connect_timeout=0.5, socket_timeout=1) as store:
                key = f"ltl:study:{user_id}:{int(time.time()) // 60}"
                with store.pipeline() as pipe:
                    hits, _ = pipe.incr(key).expire(key, 120).execute()
            if hits > settings.AI_REQUESTS_PER_MINUTE:
                raise HTTPException(429, "Study request limit reached. Try again shortly.", headers={"Retry-After": "60"})
            return
        except RedisError:
            pass
    rate_limiter.check(f"study:{user_id}", settings.AI_REQUESTS_PER_MINUTE, 60)
