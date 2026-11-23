from __future__ import annotations

from rest_framework import serializers

from apps.geo.models import Currency
from apps.trips.models import Trip

from ..models import Booking, Passenger


class PassengerInputSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=255)
    phone = serializers.CharField(max_length=16, required=False, allow_blank=True)
    seat_number = serializers.CharField(max_length=8, required=False, allow_blank=True)


class BookingCreateSerializer(serializers.Serializer):
    trip = serializers.PrimaryKeyRelatedField(
        queryset=Trip.objects.filter(status=Trip.Status.PUBLISHED)
    )
    passengers = PassengerInputSerializer(many=True)
    contact_phone = serializers.CharField(max_length=16, required=False, allow_blank=True)
    display_currency = serializers.SlugRelatedField(
        slug_field="code",
        queryset=Currency.objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )

    def validate_passengers(self, value):
        if not value:
            raise serializers.ValidationError("At least one passenger is required.")
        return value


class PassengerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Passenger
        fields = ["full_name", "phone", "seat_number"]


class BookingSerializer(serializers.ModelSerializer):
    currency = serializers.CharField(source="currency.code", read_only=True)
    display_currency = serializers.CharField(source="display_currency_id", read_only=True)
    passengers = PassengerSerializer(many=True, read_only=True)

    class Meta:
        model = Booking
        fields = [
            "id",
            "reference",
            "trip",
            "status",
            "quantity",
            "currency",
            "unit_price",
            "ticket_total",
            "display_currency",
            "display_total",
            "display_rate",
            "hold_expires_at",
            "passengers",
            "created_at",
        ]
        read_only_fields = fields
