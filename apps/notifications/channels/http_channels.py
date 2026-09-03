from __future__ import annotations

import requests
from django.conf import settings

from .base import ChannelResult, NotificationChannel

# Endpoints/payloads are provisional until each provider is signed up
# (Africa's Talking / Twilio for SMS, WhatsApp Business API, FCM for push).


class _HttpChannel(NotificationChannel):
    url_setting = ""
    key_setting = ""

    def send(self, *, to: str, subject: str, body: str) -> ChannelResult:
        url = getattr(settings, self.url_setting)
        api_key = getattr(settings, self.key_setting)
        try:
            resp = requests.post(
                url,
                json={"to": to, "message": body, "subject": subject},
                headers={"Authorization": f"Bearer {api_key}"},
                timeout=20,
            )
            resp.raise_for_status()
        except Exception as exc:
            return ChannelResult(status="FAILED", raw={"error": str(exc)})
        return ChannelResult(
            status="SENT", provider_reference=resp.json().get("id", ""), raw=resp.json()
        )


class SMSChannel(_HttpChannel):
    key = "SMS"
    url_setting = "SMS_API_URL"
    key_setting = "SMS_API_KEY"


class WhatsAppChannel(_HttpChannel):
    key = "WHATSAPP"
    url_setting = "WHATSAPP_API_URL"
    key_setting = "WHATSAPP_API_KEY"


class PushChannel(_HttpChannel):
    key = "PUSH"
    url_setting = "PUSH_API_URL"
    key_setting = "PUSH_API_KEY"
