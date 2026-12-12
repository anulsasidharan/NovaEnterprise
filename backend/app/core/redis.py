"""Redis client factory.  Returns fakeredis when USE_FAKE_REDIS=true (the default)."""
from .config import get_settings


def get_redis():
    """Return a synchronous Redis-compatible client."""
    s = get_settings()
    if s.use_fake_redis:
        import fakeredis
        return fakeredis.FakeRedis(decode_responses=True)
    import redis as _redis
    return _redis.from_url(s.redis_url, decode_responses=True)
