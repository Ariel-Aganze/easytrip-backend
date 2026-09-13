# config/settings/test.py   → fast settings for the test suite
import tempfile

from .base import *  # noqa: F401,F403

# Fast, insecure password hashing — fine for tests only
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
MEDIA_ROOT = tempfile.mkdtemp()
TESTING = True  # makes get_redis() use fakeredis
CELERY_TASK_ALWAYS_EAGER = True  # tasks run inline; no broker needed in tests
