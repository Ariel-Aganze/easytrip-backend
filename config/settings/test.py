# config/settings/test.py   → fast settings for the test suite
from .base import *  # noqa: F401,F403

# Fast, insecure password hashing — fine for tests only
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
