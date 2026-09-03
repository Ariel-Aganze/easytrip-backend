from __future__ import annotations

from django.conf import settings
from django.core.mail import send_mail

from .base import ChannelResult, NotificationChannel


class EmailChannel(NotificationChannel):
    key = "EMAIL"

    def send(self, *, to: str, subject: str, body: str) -> ChannelResult:
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [to], fail_silently=False)
        return ChannelResult(status="SENT", provider_reference="")
