"""Rate limits for abuse-prone endpoints (SRS §29: protection des API,
détection d'activités suspectes). Rates live in settings
REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"], keyed by scope."""

from __future__ import annotations

from rest_framework.throttling import ScopedRateThrottle


class WriteScopedRateThrottle(ScopedRateThrottle):
    """Like ScopedRateThrottle, but only counts writes (POST/PUT/PATCH/DELETE),
    so browsing a list never eats into the budget for creating things."""

    def allow_request(self, request, view):
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return True
        return super().allow_request(request, view)
