from __future__ import annotations

from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel


class Network(models.TextChoices):
    MPESA = "MPESA", "M-Pesa"
    AIRTEL_MONEY = "AIRTEL_MONEY", "Airtel Money"
    ORANGE_MONEY = "ORANGE_MONEY", "Orange Money"
    MTN_MOMO = "MTN_MOMO", "MTN MoMo"


class Payment(BaseModel):
    """An inbound customer payment for a booking (§15 'Customer Payment')."""

    class Status(models.TextChoices):
        INITIATED = "INITIATED", _("Initiated")
        PENDING = "PENDING", _("Pending")
        SUCCESS = "SUCCESS", _("Success")
        FAILED = "FAILED", _("Failed")

    booking = models.ForeignKey(
        "bookings.Booking", on_delete=models.PROTECT, related_name="payments"
    )
    reference = models.CharField(max_length=20, unique=True)
    provider = models.CharField(max_length=20)
    network = models.CharField(max_length=16, choices=Network.choices)
    msisdn = models.CharField(max_length=16)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.ForeignKey("geo.Currency", on_delete=models.PROTECT, related_name="payments")
    status = models.CharField(
        max_length=12, choices=Status.choices, default=Status.INITIATED, db_index=True
    )
    provider_reference = models.CharField(max_length=128, blank=True)
    failure_reason = models.CharField(max_length=255, blank=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    raw = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["booking", "status"])]

    def __str__(self) -> str:
        return f"{self.reference} [{self.status}]"


class Payout(BaseModel):
    """An outbound payout of the operator's share (§15 'Operator Payout')."""

    class Status(models.TextChoices):
        PENDING = "PENDING", _("Pending")
        PROCESSING = "PROCESSING", _("Processing")
        SUCCESS = "SUCCESS", _("Success")
        FAILED = "FAILED", _("Failed")

    booking = models.OneToOneField(
        "bookings.Booking", on_delete=models.PROTECT, related_name="payout"
    )
    reference = models.CharField(max_length=20, unique=True)
    operator = models.ForeignKey(
        "operators.Operator", on_delete=models.PROTECT, related_name="payouts"
    )
    payout_account = models.ForeignKey(
        "operators.PayoutAccount",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="payouts",
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.ForeignKey("geo.Currency", on_delete=models.PROTECT, related_name="payouts")
    status = models.CharField(
        max_length=12, choices=Status.choices, default=Status.PENDING, db_index=True
    )
    provider = models.CharField(max_length=20, blank=True)
    provider_reference = models.CharField(max_length=128, blank=True)
    attempts = models.PositiveIntegerField(default=0)
    failure_reason = models.CharField(max_length=255, blank=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    raw = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.reference} [{self.status}]"


class WebhookEvent(BaseModel):
    """De-duplication ledger: a provider event is processed at most once."""

    provider = models.CharField(max_length=20)
    event_id = models.CharField(max_length=128)
    kind = models.CharField(max_length=16)
    payload = models.JSONField(default=dict, blank=True)
    processed = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["provider", "event_id"], name="uq_webhook_provider_event"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.provider}:{self.event_id}"
