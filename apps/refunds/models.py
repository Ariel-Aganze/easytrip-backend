from __future__ import annotations

from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel


class CancellationPolicy(BaseModel):
    """A refund policy. operator=null is the platform-wide default."""

    operator = models.ForeignKey(
        "operators.Operator",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="cancellation_policies",
    )
    name = models.CharField(max_length=128)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["operator_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["operator"],
                condition=models.Q(is_active=True, operator__isnull=False),
                name="uq_active_policy_per_operator",
            ),
        ]

    def __str__(self) -> str:
        return self.name


class CancellationTier(BaseModel):
    """`>= min_hours_before` departure grants `refund_percentage`."""

    policy = models.ForeignKey(CancellationPolicy, on_delete=models.CASCADE, related_name="tiers")
    min_hours_before = models.PositiveIntegerField()
    refund_percentage = models.DecimalField(max_digits=5, decimal_places=2)

    class Meta:
        ordering = ["-min_hours_before"]
        constraints = [
            models.UniqueConstraint(
                fields=["policy", "min_hours_before"], name="uq_tier_policy_hours"
            ),
            models.CheckConstraint(
                condition=models.Q(refund_percentage__gte=0) & models.Q(refund_percentage__lte=100),
                name="ck_tier_percentage_0_100",
            ),
        ]

    def __str__(self) -> str:
        return f"≥{self.min_hours_before}h → {self.refund_percentage}%"


class Refund(BaseModel):
    """The reverse money flow for a cancelled booking (§20)."""

    class Status(models.TextChoices):
        PENDING = "PENDING", _("Pending")
        PROCESSING = "PROCESSING", _("Processing")
        SUCCESS = "SUCCESS", _("Success")
        FAILED = "FAILED", _("Failed")

    booking = models.OneToOneField(
        "bookings.Booking", on_delete=models.PROTECT, related_name="refund"
    )
    reference = models.CharField(max_length=20, unique=True)
    reason = models.CharField(max_length=255, blank=True)

    refund_percentage = models.DecimalField(max_digits=5, decimal_places=2)
    refund_amount = models.DecimalField(max_digits=12, decimal_places=2)  # back to customer
    operator_clawback = models.DecimalField(
        max_digits=12, decimal_places=2
    )  # reclaimed from operator
    platform_adjustment = models.DecimalField(
        max_digits=12, decimal_places=2
    )  # commission returned
    currency = models.ForeignKey("geo.Currency", on_delete=models.PROTECT, related_name="refunds")

    status = models.CharField(
        max_length=12, choices=Status.choices, default=Status.PENDING, db_index=True
    )
    provider_reference = models.CharField(max_length=128, blank=True)
    failure_reason = models.CharField(max_length=255, blank=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    raw = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.reference} [{self.status}]"
