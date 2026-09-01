from __future__ import annotations

from rest_framework import serializers

from apps.bookings.models import Booking

from ..models import Network, Payment


class PaymentInitiateSerializer(serializers.Serializer):
    booking = serializers.PrimaryKeyRelatedField(queryset=Booking.objects.all())
    network = serializers.ChoiceField(choices=Network.choices)
    msisdn = serializers.CharField(max_length=16)


class PaymentSerializer(serializers.ModelSerializer):
    currency = serializers.CharField(source="currency.code", read_only=True)

    class Meta:
        model = Payment
        fields = [
            "id",
            "reference",
            "booking",
            "status",
            "amount",
            "currency",
            "network",
            "provider_reference",
            "created_at",
        ]
        read_only_fields = fields
