from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel


class Event(models.TextChoices):
    BOOKING_CONFIRMED = "BOOKING_CONFIRMED", _("Booking confirmed")
    BOOKING_CANCELLED = "BOOKING_CANCELLED", _("Booking cancelled")


class Channel(models.TextChoices):
    EMAIL = "EMAIL", _("Email")
    SMS = "SMS", _("SMS")
    WHATSAPP = "WHATSAPP", _("WhatsApp")
    PUSH = "PUSH", _("Push")


class Language(models.TextChoices):
    EN = "en", _("English")
    FR = "fr", _("Français")


class NotificationTemplate(BaseModel):
    event = models.CharField(max_length=32, choices=Event.choices)
    channel = models.CharField(max_length=12, choices=Channel.choices)
    language = models.CharField(max_length=5, choices=Language.choices, default=Language.EN)
    subject = models.CharField(max_length=255, blank=True)
    body = models.TextField()
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["event", "channel", "language"], name="uq_template_event_channel_lang"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.event}/{self.channel}/{self.language}"


class Notification(BaseModel):
    """Outbox row: one attempt to deliver one message on one channel."""

    class Status(models.TextChoices):
        PENDING = "PENDING", _("Pending")
        SENT = "SENT", _("Sent")
        FAILED = "FAILED", _("Failed")

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="notifications",
    )
    event = models.CharField(max_length=32, choices=Event.choices)
    channel = models.CharField(max_length=12, choices=Channel.choices)
    to_address = models.CharField(max_length=255)
    subject = models.CharField(max_length=255, blank=True)
    body = models.TextField()
    status = models.CharField(
        max_length=12, choices=Status.choices, default=Status.PENDING, db_index=True
    )
    provider_reference = models.CharField(max_length=128, blank=True)
    failure_reason = models.CharField(max_length=255, blank=True)
    attempts = models.PositiveIntegerField(default=0)
    dedupe_key = models.CharField(max_length=255, null=True, blank=True, unique=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.event}/{self.channel} -> {self.to_address} [{self.status}]"


class NotificationPreference(BaseModel):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notification_preference"
    )
    language = models.CharField(max_length=5, choices=Language.choices, default=Language.EN)
    email_enabled = models.BooleanField(default=True)
    sms_enabled = models.BooleanField(default=True)
    whatsapp_enabled = models.BooleanField(default=True)
    push_enabled = models.BooleanField(default=True)

    def __str__(self) -> str:
        return f"prefs({self.user_id})"


class DeviceToken(BaseModel):
    """A mobile device registered for push notifications (FCM token)."""

    class Platform(models.TextChoices):
        ANDROID = "ANDROID", "Android"
        IOS = "IOS", "iOS"
        WEB = "WEB", "Web"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="device_tokens"
    )
    token = models.CharField(max_length=512, unique=True)
    platform = models.CharField(max_length=8, choices=Platform.choices)
    is_active = models.BooleanField(default=True)
    last_seen_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-last_seen_at"]

    def __str__(self) -> str:
        return f"{self.user_id} {self.platform} …{self.token[-8:]}"
