from django.conf import settings

from .africastalking import AfricasTalkingSMSChannel
from .base import ChannelResult, NotificationChannel
from .console import ConsoleChannel
from .email import EmailChannel
from .fcm import FCMPushChannel
from .http_channels import PushChannel, SMSChannel, WhatsAppChannel

__all__ = ["NotificationChannel", "ChannelResult", "get_channel"]

# Which provider handles each channel (settings SMS_PROVIDER / PUSH_PROVIDER).
# "http" is the generic JSON gateway in http_channels.py.
_PROVIDERS = {
    "SMS": {"africastalking": AfricasTalkingSMSChannel, "http": SMSChannel},
    "PUSH": {"fcm": FCMPushChannel, "http": PushChannel},
    "EMAIL": {"django": EmailChannel},
    "WHATSAPP": {"http": WhatsAppChannel},
}
_SETTING = {"SMS": "SMS_PROVIDER", "PUSH": "PUSH_PROVIDER"}
_DEFAULT = {"SMS": "http", "PUSH": "http", "EMAIL": "django", "WHATSAPP": "http"}


def get_channel(key: str) -> NotificationChannel:
    if settings.NOTIFICATIONS_FORCE_CONSOLE:
        return ConsoleChannel(key)
    provider = getattr(settings, _SETTING.get(key, ""), "") or _DEFAULT[key]
    try:
        return _PROVIDERS[key][provider]()
    except KeyError:
        raise ValueError(f"Unknown {key} provider {provider!r}") from None
