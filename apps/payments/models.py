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
        CANCELLED = "CANCELLED", _("Cancelled")  # nothing owed (booking fully refunded)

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
    # gross_amount = operator's entitlement for this booking (after any refund);
    # deducted_amount = outstanding clawback debt recovered from it;
    # amount = what is actually sent (gross - deducted).
    gross_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    deducted_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.ForeignKey("geo.Currency", on_delete=models.PROTECT, related_name="payouts")
    release_after = models.DateTimeField(
        null=True, blank=True, help_text=_("Not sent before this time (null = immediately).")
    )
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
        indexes = [models.Index(fields=["status", "release_after"])]

    def __str__(self) -> str:
        return f"{self.reference} [{self.status}]"


class OperatorLedgerEntry(BaseModel):
    """Money the operator owes the platform, and its recovery.

    CLAWBACK (negative): a refund was issued after the operator was already
    paid for that booking. RECOVERY (positive): part of a later payout was
    withheld to settle that debt. Outstanding debt per currency is
    -sum(amount) over the operator's entries.
    """

    class Kind(models.TextChoices):
        CLAWBACK = "CLAWBACK", _("Clawback")
        RECOVERY = "RECOVERY", _("Recovery")

    operator = models.ForeignKey(
        "operators.Operator", on_delete=models.PROTECT, related_name="ledger_entries"
    )
    currency = models.ForeignKey(
        "geo.Currency", on_delete=models.PROTECT, related_name="ledger_entries"
    )
    kind = models.CharField(max_length=12, choices=Kind.choices)
    amount = models.DecimalField(max_digits=12, decimal_places=2)  # signed
    booking = models.ForeignKey(
        "bookings.Booking",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="ledger_entries",
    )
    payout = models.ForeignKey(
        Payout, on_delete=models.PROTECT, null=True, blank=True, related_name="ledger_entries"
    )
    refund = models.ForeignKey(
        "refunds.Refund",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="ledger_entries",
    )
    note = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["operator", "currency"])]
        constraints = [
            # One recovery per payout, one clawback per refund.
            models.UniqueConstraint(
                fields=["payout"],
                condition=models.Q(kind="RECOVERY"),
                name="uq_ledger_recovery_per_payout",
            ),
            models.UniqueConstraint(
                fields=["refund"],
                condition=models.Q(kind="CLAWBACK"),
                name="uq_ledger_clawback_per_refund",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.operator_id} {self.kind} {self.amount} {self.currency_id}"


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
