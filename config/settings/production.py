# 📄 config/settings/production.py   → hardened
from .base import *  # noqa: F401,F403

DEBUG = False

# Email: any SMTP provider (SES, Postmark, Mailgun, Brevo, ...), e.g.
#   EMAIL_URL=smtp+tls://user:password@email-smtp.eu-west-1.amazonaws.com:587
# Without EMAIL_URL emails are printed to the log (nothing is sent).
_email = env.email_url("EMAIL_URL", default="consolemail://")  # noqa: F405
EMAIL_BACKEND = _email["EMAIL_BACKEND"]
for _k in (
    "EMAIL_HOST",
    "EMAIL_PORT",
    "EMAIL_HOST_USER",
    "EMAIL_HOST_PASSWORD",
    "EMAIL_USE_TLS",
    "EMAIL_USE_SSL",
):
    if _k in _email:
        globals()[_k] = _email[_k]

# HTTPS / security headers
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 60 * 60 * 24 * 365  # 1 year
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")  # behind Render's proxy
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_CONTENT_TYPE_NOSNIFF = True

# Serve static files via WhiteNoise
MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")  # noqa: F405
STORAGES = {
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
}

# The web app's origin(s) may call the API; set from the environment
CORS_ALLOWED_ORIGINS = env.list("CORS_ALLOWED_ORIGINS", default=[])  # noqa: F405

# Error reporting: enabled when SENTRY_DSN is set (sentry-sdk is in production.txt).
SENTRY_DSN = env("SENTRY_DSN", default="")  # noqa: F405
if SENTRY_DSN:
    import sentry_sdk
    from sentry_sdk.integrations.celery import CeleryIntegration
    from sentry_sdk.integrations.django import DjangoIntegration

    sentry_sdk.init(
        dsn=SENTRY_DSN,
        integrations=[DjangoIntegration(), CeleryIntegration()],
        environment=env("SENTRY_ENVIRONMENT", default="production"),  # noqa: F405
        traces_sample_rate=0.0,
        send_default_pii=False,  # no user IPs / cookies / request bodies
    )
