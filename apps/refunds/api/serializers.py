from __future__ import annotations

from rest_framework import serializers

from apps.bookings.models import Booking

from ..models import Refund


class RefundRequestSerializer(serializers.Serializer):
    booking = serializers.PrimaryKeyRelatedField(queryset=Booking.objects.all())
    reason = serializers.CharField(required=False, allow_blank=True)


class RefundSerializer(serializers.ModelSerializer):
    currency = serializers.CharField(source="currency.code", read_only=True)

    class Meta:
        model = Refund
        fields = [
            "id",
            "reference",
            "booking",
            "kind",
            "status",
            "refund_percentage",
            "refund_amount",
            "currency",
            "reason",
            "created_at",
            "processed_at",
        ]
        read_only_fields = fields


class RefundAdminSerializer(RefundSerializer):
    class Meta(RefundSerializer.Meta):
        fields = RefundSerializer.Meta.fields + [
            "payment",
            "operator_clawback",
            "platform_adjustment",
            "provider_reference",
            "failure_reason",
        ]
