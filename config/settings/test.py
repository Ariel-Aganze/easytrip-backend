# config/settings/test.py   → fast settings for the test suite
import tempfile

from .base import *  # noqa: F401,F403

# Fast, insecure password hashing — fine for tests only
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
MEDIA_ROOT = tempfile.mkdtemp()
TESTING = True  # makes get_redis() use fakeredis
CELERY_TASK_ALWAYS_EAGER = True  # tasks run inline; no broker needed in tests

# No Redis in tests: in-memory cache, and throttles high enough to never trip
# (test_throttling.py lowers them explicitly).
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
REST_FRAMEWORK = {
    **REST_FRAMEWORK,  # noqa: F405
    "DEFAULT_THROTTLE_RATES": {
        scope: "10000/min"
        for scope in REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]  # noqa: F405
    },
}
