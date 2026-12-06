# config/settings/base.py   → shared by every environment; reads config from the environment
from datetime import timedelta
from pathlib import Path

import environ

# repo root = three levels up from this file (config/settings/base.py)
BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env(DEBUG=(bool, False))
environ.Env.read_env(BASE_DIR / ".env")  # load .env when present (local/dev)

# --- Core -------------------------------------------------------------------
SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = env("DEBUG")
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=[])

# --- Applications -----------------------------------------------------------
DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]
THIRD_PARTY_APPS = [
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "corsheaders",
    "drf_spectacular",
]
LOCAL_APPS = [
    "apps.common",
    "apps.accounts",
    "apps.geo",
    "apps.operators",
    "apps.fleet",
    "apps.routing",
    "apps.trips",
    "apps.pricing",
    "apps.bookings",
    "apps.payments",
    "apps.ticketing",
    "apps.refunds",
    "apps.ratings",
    "apps.notifications",
    "apps.search",
    "apps.dashboards",
    "apps.audit",
]
INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

# --- Middleware -------------------------------------------------------------
MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    # Accept-Language (en / fr) picks the language of API messages
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# --- Database (12-factor: a single DATABASE_URL) ----------------------------
DATABASES = {"default": env.db("DATABASE_URL")}
DATABASES["default"]["ATOMIC_REQUESTS"] = True  # each request wrapped in a transaction

# --- Authentication ---------------------------------------------------------
AUTH_USER_MODEL = "accounts.User"  # our custom user (defined in Step 1.7)

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# --- Internationalisation (French + English, per the brief) -----------------
LANGUAGE_CODE = "en"
LANGUAGES = [("en", "English"), ("fr", "Français")]
TIME_ZONE = "UTC"  # store UTC; localise per country at the edges
USE_I18N = True
LOCALE_PATHS = [BASE_DIR / "locale"]
USE_TZ = True

# --- Static files -----------------------------------------------------------
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

# --- Django REST Framework --------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    # Secure by default: every endpoint requires auth unless it opts out.
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_PAGINATION_CLASS": "apps.common.pagination.DefaultPagination",
    "PAGE_SIZE": 20,
    "EXCEPTION_HANDLER": "apps.common.exceptions.custom_exception_handler",
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    # Per-endpoint limits (views opt in with `throttle_scope`). Counts live in
    # the default cache (Redis), so they hold across all API workers.
    "DEFAULT_THROTTLE_RATES": {
        "login": env("THROTTLE_LOGIN", default="10/min"),
        "register": env("THROTTLE_REGISTER", default="5/hour"),
        "otp": env("THROTTLE_OTP", default="5/hour"),
        "otp_verify": env("THROTTLE_OTP_VERIFY", default="20/hour"),
        "booking": env("THROTTLE_BOOKING", default="20/hour"),
        "payment": env("THROTTLE_PAYMENT", default="20/hour"),
        "ticket_validate": env("THROTTLE_TICKET_VALIDATE", default="600/hour"),
    },
    "NUM_PROXIES": env.int("NUM_PROXIES", default=1),  # behind Render's proxy: real client IP
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=30),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
}

SPECTACULAR_SETTINGS = {
    "TITLE": "EASYTRIP API",
    "DESCRIPTION": "Regional transport booking and payment platform.",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    # Name each choice set explicitly, so generated clients get readable types
    # (otherwise many models' "status" fields collide as Status1a2Enum, ...).
    "ENUM_NAME_OVERRIDES": {
        "UserRoleEnum": "apps.accounts.models.User.Role",
        "PublicRoleEnum": [("CUSTOMER", "Customer"), ("OPERATOR", "Operator")],
        "StaffRoleEnum": [("AGENT", "Agent"), ("ADMIN", "Administrator")],
        "LanguageEnum": "apps.geo.models.Country.Language",
        "MobileMoneyNetworkEnum": "apps.payments.models.Network",
        "BookingStatusEnum": "apps.bookings.models.Booking.Status",
        "PaymentStatusEnum": "apps.payments.models.Payment.Status",
        "PayoutStatusEnum": "apps.payments.models.Payout.Status",
        "LedgerEntryKindEnum": "apps.payments.models.OperatorLedgerEntry.Kind",
        "RefundStatusEnum": "apps.refunds.models.Refund.Status",
        "RefundKindEnum": "apps.refunds.models.Refund.Kind",
        "TicketStatusEnum": "apps.ticketing.models.Ticket.Status",
        "TripStatusEnum": "apps.trips.models.Trip.Status",
        "VehicleStatusEnum": "apps.fleet.models.Vehicle.Status",
        "DriverStatusEnum": "apps.fleet.models.Driver.Status",
        "OperatorStatusEnum": "apps.operators.models.Operator.Status",
        "DocumentStatusEnum": "apps.operators.models.OperatorDocument.Status",
        "AgentMembershipStatusEnum": "apps.operators.models.AgentMembership.Status",
        "NotificationStatusEnum": "apps.notifications.models.Notification.Status",
    },
}

REDIS_URL = env("REDIS_URL", default="redis://localhost:6379/0")
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": env("CACHE_URL", default="redis://localhost:6379/2"),
        "KEY_PREFIX": "easytrip",
    }
}
BOOKING_HOLD_SECONDS = env.int("BOOKING_HOLD_SECONDS", default=600)  # 10-minute hold
TESTING = False

PAYMENT_PROVIDER = env("PAYMENT_PROVIDER", default="mock")  # "mock" | "onafriq"

# Operator payouts. IMMEDIATE = pay as soon as the customer pays (SRS §14).
# AFTER_DEPARTURE = hold until departure + PAYOUT_RELEASE_DELAY_HOURS, which
# makes clawbacks on late cancellations rarely necessary.
PAYOUT_RELEASE_MODE = env("PAYOUT_RELEASE_MODE", default="IMMEDIATE")
PAYOUT_RELEASE_DELAY_HOURS = env.int("PAYOUT_RELEASE_DELAY_HOURS", default=2)
PAYOUT_MAX_ATTEMPTS = env.int("PAYOUT_MAX_ATTEMPTS", default=10)
PAYOUT_STALE_MINUTES = env.int("PAYOUT_STALE_MINUTES", default=10)  # stuck PENDING -> resend
# Customer payments without a webhook: ask the provider after this long...
PAYMENT_STALE_MINUTES = env.int("PAYMENT_STALE_MINUTES", default=15)
# ...and stop asking (mark FAILED) after this long.
PAYMENT_TIMEOUT_HOURS = env.int("PAYMENT_TIMEOUT_HOURS", default=24)
TRIP_COMPLETE_GRACE_HOURS = env.int("TRIP_COMPLETE_GRACE_HOURS", default=6)
# SRS §23: vehicles "pourront" be verified before selling. When True, only
# admin-verified vehicles can be used on published trips.
REQUIRE_VEHICLE_VERIFICATION = env.bool("REQUIRE_VEHICLE_VERIFICATION", default=False)

# SMS one-time codes (phone verification, password reset)
OTP_LENGTH = 6
OTP_TTL_SECONDS = env.int("OTP_TTL_SECONDS", default=600)
OTP_MAX_ATTEMPTS = env.int("OTP_MAX_ATTEMPTS", default=5)
OTP_RESEND_SECONDS = env.int("OTP_RESEND_SECONDS", default=60)

# Ops alerts (auto-refunds, money anomalies) are emailed here and logged.
# Format: "Name <email>,Other <email2>"
ADMINS = [tuple(a.strip().rstrip(">").split(" <")) for a in env.list("DJANGO_ADMINS", default=[])]
PAYMENTS_WEBHOOK_SECRET = env("PAYMENTS_WEBHOOK_SECRET", default="dev-webhook-secret")
ONAFRIQ_BASE_URL = env("ONAFRIQ_BASE_URL", default="")
ONAFRIQ_API_KEY = env("ONAFRIQ_API_KEY", default="")
ONAFRIQ_API_SECRET = env("ONAFRIQ_API_SECRET", default="")

NOTIFICATIONS_FORCE_CONSOLE = env.bool("NOTIFICATIONS_FORCE_CONSOLE", default=True)
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="EASYTRIP <no-reply@easytrip.africa>")
# SMS: "africastalking" (recommended) or "http" (generic JSON gateway below)
SMS_PROVIDER = env("SMS_PROVIDER", default="http")
AT_USERNAME = env("AT_USERNAME", default="sandbox")
AT_API_KEY = env("AT_API_KEY", default="")
AT_SENDER_ID = env("AT_SENDER_ID", default="")  # approved alphanumeric sender, optional
# Push: "fcm" (Firebase HTTP v1) or "http"
PUSH_PROVIDER = env("PUSH_PROVIDER", default="http")
FCM_SERVICE_ACCOUNT = env("FCM_SERVICE_ACCOUNT", default="")  # path to JSON or the JSON itself
FCM_PROJECT_ID = env("FCM_PROJECT_ID", default="")  # defaults to the service account's
SMS_API_URL = env("SMS_API_URL", default="")
SMS_API_KEY = env("SMS_API_KEY", default="")
WHATSAPP_API_URL = env("WHATSAPP_API_URL", default="")
WHATSAPP_API_KEY = env("WHATSAPP_API_KEY", default="")
PUSH_API_URL = env("PUSH_API_URL", default="")
PUSH_API_KEY = env("PUSH_API_KEY", default="")

CELERY_BROKER_URL = env("CELERY_BROKER_URL", default="redis://localhost:6379/1")
CELERY_RESULT_BACKEND = env("CELERY_RESULT_BACKEND", default="redis://localhost:6379/1")
CELERY_TASK_ALWAYS_EAGER = env.bool("CELERY_TASK_ALWAYS_EAGER", default=False)
CELERY_TASK_EAGER_PROPAGATES = True
CELERY_TIMEZONE = "UTC"
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"

CELERY_BEAT_SCHEDULE = {
    "expire-stale-bookings": {
        "task": "apps.bookings.tasks.expire_stale_bookings_task",
        "schedule": 300,  # every 5 minutes
    },
    "reconcile-payouts": {
        # Creates missing payouts, sends due/stuck ones, retries failures.
        "task": "apps.payments.tasks.reconcile_payouts_task",
        "schedule": 600,  # every 10 minutes
    },
    "reconcile-pending-payments": {
        "task": "apps.payments.tasks.reconcile_pending_payments_task",
        "schedule": 600,  # every 10 minutes
    },
    "retry-failed-refunds": {
        "task": "apps.refunds.tasks.retry_failed_refunds_task",
        "schedule": 900,
    },
    "complete-finished-trips": {
        "task": "apps.trips.tasks.complete_finished_trips_task",
        "schedule": 1800,  # every 30 minutes
    },
    "retry-failed-notifications": {
        "task": "apps.notifications.tasks.retry_failed_notifications_task",
        "schedule": 900,
    },
}
