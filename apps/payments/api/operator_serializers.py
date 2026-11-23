from __future__ import annotations

from rest_framework import serializers

from ..models import Payout


def mask_msisdn(msisdn: str) -> str:
    return f"•••• {msisdn[-4:]}" if len(msisdn) >= 4 else "••••"


class OperatorPayoutSerializer(serializers.ModelSerializer):
    """One booking's payout. gross/commission are the booking's ticket total and
    platform commission; entitlement is the operator's share after any refund;
    deducted_amount is clawback debt withheld; amount is what was (or will be) sent."""

    booking_reference = serializers.CharField(source="booking.reference")
    gross = serializers.DecimalField(source="booking.ticket_total", max_digits=12, decimal_places=2)
    commission = serializers.DecimalField(
        source="booking.commission_amount", max_digits=12, decimal_places=2
    )
    entitlement = serializers.DecimalField(source="gross_amount", max_digits=12, decimal_places=2)
    currency = serializers.CharField(source="currency.code")
    destination = serializers.SerializerMethodField()
    paid_at = serializers.DateTimeField(source="processed_at")

    class Meta:
        model = Payout
        fields = [
            "id",
            "reference",
            "booking_reference",
            "gross",
            "commission",
            "entitlement",
            "deducted_amount",
            "amount",
            "currency",
            "status",
            "failure_reason",
            "destination",
            "release_after",
            "attempts",
            "created_at",
            "paid_at",
        ]
        read_only_fields = fields

    def get_destination(self, obj) -> str | None:
        account = obj.payout_account
        if account is None:
            return None
        return f"{account.get_provider_display()} {mask_msisdn(account.msisdn)}"
