from django.conf import settings

from .base import ChannelResult, NotificationChannel
from .console import ConsoleChannel
from .email import EmailChannel
from .http_channels import PushChannel, SMSChannel, WhatsAppChannel

__all__ = ["NotificationChannel", "ChannelResult", "get_channel"]

_REAL = {"EMAIL": EmailChannel, "SMS": SMSChannel, "WHATSAPP": WhatsAppChannel, "PUSH": PushChannel}


def get_channel(key: str) -> NotificationChannel:
    if settings.NOTIFICATIONS_FORCE_CONSOLE:
        return ConsoleChannel(key)
    return _REAL[key]()
