from __future__ import annotations

from django.utils.translation import gettext as _
from rest_framework import serializers

from apps.geo.fields import LocalDateTimeField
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
            raise serializers.ValidationError(_("At least one passenger is required."))
        return value


class PassengerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Passenger
        fields = ["full_name", "phone", "seat_number"]


class BookingSerializer(serializers.ModelSerializer):
    currency = serializers.CharField(source="currency.code", read_only=True)
    display_currency = serializers.CharField(source="display_currency_id", read_only=True)
    passengers = PassengerSerializer(many=True, read_only=True)
    trip_label = serializers.SerializerMethodField()
    departure_datetime = serializers.DateTimeField(source="trip.departure_datetime", read_only=True)
    departure_local = LocalDateTimeField(source="trip")
    timezone = serializers.CharField(source="trip.route.origin.timezone", read_only=True)
    operator_name = serializers.CharField(source="trip.operator.display_name", read_only=True)
    can_review = serializers.SerializerMethodField()
    refund_status = serializers.SerializerMethodField()
    refund_amount = serializers.SerializerMethodField()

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
            "trip_label",
            "departure_datetime",
            "departure_local",
            "timezone",
            "operator_name",
            "can_review",
            "refund_status",
            "refund_amount",
            "created_at",
        ]
        read_only_fields = fields

    def get_trip_label(self, obj) -> str:
        return f"{obj.trip.route.origin.name} → {obj.trip.route.destination.name}"

    def get_can_review(self, obj) -> bool:
        """Confirmed, departed, and not reviewed yet (mirrors ratings.create_review)."""
        from django.utils import timezone

        from apps.ratings.models import Review

        return (
            obj.status == Booking.Status.CONFIRMED
            and obj.trip.departure_datetime <= timezone.now()
            and not Review.objects.filter(booking=obj).exists()
        )

    def _refund(self, obj):
        refunds = sorted(obj.refunds.all(), key=lambda r: r.created_at)
        return refunds[-1] if refunds else None

    def get_refund_status(self, obj) -> str | None:
        refund = self._refund(obj)
        return refund.status if refund else None

    def get_refund_amount(self, obj) -> str | None:
        refund = self._refund(obj)
        return str(refund.refund_amount) if refund else None
