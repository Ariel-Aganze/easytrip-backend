"""One-time SMS codes for phone verification and password reset (SRS §29:
authentification sécurisée).

Codes live only in Redis, hashed, with a TTL and an attempt limit; they are
sent straight to the SMS channel and never stored in the notifications outbox.
"""

from __future__ import annotations

import hmac
import json
import logging
import secrets

from django.conf import settings
from django.utils.translation import gettext as _

from apps.common.exceptions import ApplicationError
from apps.common.redis import get_redis

logger = logging.getLogger(__name__)

VERIFY_PHONE = "verify_phone"
RESET_PASSWORD = "reset_password"
PURPOSES = {VERIFY_PHONE, RESET_PASSWORD}

_MESSAGES = {
    "en": "EASYTRIP: your code is {code}. It expires in {minutes} minutes. Never share it.",
    "fr": "EASYTRIP : votre code est {code}. Il expire dans {minutes} minutes. Ne le partagez pas.",
}


def _key(purpose: str, phone: str) -> str:
    return f"easytrip:otp:{purpose}:{phone}"


def _hash(code: str, phone: str) -> str:
    return hmac.new(settings.SECRET_KEY.encode(), f"{phone}:{code}".encode(), "sha256").hexdigest()


def _send_sms(phone: str, body: str) -> None:
    from apps.notifications.channels import get_channel

    result = get_channel("SMS").send(to=phone, subject="", body=body)
    if result.status != "SENT":
        logger.error("OTP SMS to %s failed: %s", phone, result.raw)
        raise ApplicationError(_("We couldn't send the code by SMS. Please try again shortly."))


def issue_code(*, purpose: str, phone: str, language: str = "en") -> None:
    """Create a fresh code (replacing any previous one) and SMS it."""
    assert purpose in PURPOSES
    r = get_redis()
    cooldown_key = _key(purpose, phone) + ":cooldown"
    if not r.set(cooldown_key, "1", nx=True, ex=settings.OTP_RESEND_SECONDS):
        raise ApplicationError(
            _("A code was just sent. Wait %(OTP_RESEND_SECONDS)s seconds to request another.")
            % {"OTP_RESEND_SECONDS": settings.OTP_RESEND_SECONDS}
        )
    code = f"{secrets.randbelow(10**settings.OTP_LENGTH):0{settings.OTP_LENGTH}d}"
    r.set(
        _key(purpose, phone),
        json.dumps({"hash": _hash(code, phone), "attempts": 0}),
        ex=settings.OTP_TTL_SECONDS,
    )
    template = _MESSAGES.get(language, _MESSAGES["en"])
    _send_sms(phone, template.format(code=code, minutes=settings.OTP_TTL_SECONDS // 60))


def check_code(*, purpose: str, phone: str, code: str) -> None:
    """Consume a code. Raises ApplicationError if wrong, expired or exhausted."""
    r = get_redis()
    key = _key(purpose, phone)
    raw = r.get(key)
    if raw is None:
        raise ApplicationError(_("This code has expired. Request a new one."))
    state = json.loads(raw)
    if state["attempts"] >= settings.OTP_MAX_ATTEMPTS:
        r.delete(key)
        raise ApplicationError(_("Too many wrong attempts. Request a new code."))
    if not hmac.compare_digest(state["hash"], _hash(code.strip(), phone)):
        state["attempts"] += 1
        ttl = r.ttl(key)
        r.set(key, json.dumps(state), ex=ttl if ttl and ttl > 0 else settings.OTP_TTL_SECONDS)
        raise ApplicationError(_("The code is incorrect."))
    r.delete(key)  # single use
