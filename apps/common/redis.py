from __future__ import annotations

from functools import lru_cache

from django.conf import settings


@lru_cache(maxsize=1)
def get_redis():
    """One Redis client for the process. Uses fakeredis under tests."""
    if getattr(settings, "TESTING", False):
        import fakeredis

        return fakeredis.FakeStrictRedis(decode_responses=True)
    import redis

    return redis.from_url(settings.REDIS_URL, decode_responses=True)
