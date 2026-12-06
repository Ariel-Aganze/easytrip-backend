from __future__ import annotations

from rest_framework import serializers

from apps.fleet.api.serializers import SeatSerializer
from apps.fleet.models import Driver, Vehicle
from apps.geo.fields import LocalDateTimeField
from apps.geo.models import Currency
from apps.routing.models import Route

from ..models import Trip


class TripManagementSerializer(serializers.ModelSerializer):
    """Operator-facing create/update/read."""

    route = serializers.PrimaryKeyRelatedField(queryset=Route.objects.all())
    vehicle = serializers.PrimaryKeyRelatedField(queryset=Vehicle.objects.all())
    driver = serializers.PrimaryKeyRelatedField(
        queryset=Driver.objects.all(), required=False, allow_null=True
    )
    driver_name = serializers.CharField(source="driver.full_name", read_only=True, default=None)
    currency = serializers.SlugRelatedField(slug_field="code", queryset=Currency.objects.all())
    seats_available = serializers.IntegerField(read_only=True)
    timezone = serializers.CharField(source="route.origin.timezone", read_only=True)
    departure_local = LocalDateTimeField(source="*")
    arrival_local = LocalDateTimeField(source="*", attr="arrival_datetime")

    class Meta:
        model = Trip
        fields = [
            "id",
            "route",
            "vehicle",
            "driver",
            "driver_name",
            "departure_datetime",
            "arrival_datetime",
            "timezone",
            "departure_local",
            "arrival_local",
            "price",
            "currency",
            "status",
            "total_seats",
            "seats_booked",
            "seats_available",
            "published_at",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "timezone",
            "departure_local",
            "arrival_local",
            "status",
            "total_seats",
            "seats_booked",
            "seats_available",
            "published_at",
            "created_at",
        ]


class TripSearchResultSerializer(serializers.ModelSerializer):
    """Public search result row."""

    operator_name = serializers.CharField(source="operator.display_name", read_only=True)
    origin = serializers.CharField(source="route.origin.name", read_only=True)
    destination = serializers.CharField(source="route.destination.name", read_only=True)
    vehicle_type = serializers.CharField(source="vehicle.vehicle_type.name", read_only=True)
    amenities = serializers.JSONField(source="vehicle.amenities", read_only=True)
    currency = serializers.CharField(source="currency.code", read_only=True)
    seats_available = serializers.IntegerField(read_only=True)
    duration_minutes = serializers.IntegerField(read_only=True)
    timezone = serializers.CharField(source="route.origin.timezone", read_only=True)
    departure_local = LocalDateTimeField(source="*")
    arrival_local = LocalDateTimeField(source="*", attr="arrival_datetime")

    class Meta:
        model = Trip
        fields = [
            "id",
            "operator_name",
            "origin",
            "destination",
            "departure_datetime",
            "arrival_datetime",
            "timezone",
            "departure_local",
            "arrival_local",
            "duration_minutes",
            "price",
            "currency",
            "seats_available",
            "vehicle_type",
            "amenities",
        ]


class TripDetailSerializer(TripSearchResultSerializer):
    """Public trip detail, including the seat map for selection."""

    total_seats = serializers.IntegerField(read_only=True)
    seat_selection_mode = serializers.CharField(
        source="vehicle.seat_selection_mode", read_only=True
    )
    seats = SeatSerializer(source="vehicle.seats", many=True, read_only=True)
    payment_options = serializers.SerializerMethodField()
    display = serializers.SerializerMethodField()

    class Meta(TripSearchResultSerializer.Meta):
        fields = TripSearchResultSerializer.Meta.fields + [
            "total_seats",
            "seat_selection_mode",
            "seats",
            "payment_options",
            "display",
        ]

    def get_payment_options(self, obj) -> list[dict]:
        from apps.payments.services import payment_options

        return payment_options(obj)

    def get_display(self, obj) -> dict | None:
        """Approximate price in ?display_currency= (you still pay `price` `currency`)."""
        return display_price(obj.price, obj.currency_id, self.context.get("display_currency"))


def display_price(amount, currency: str, display_currency: str | None) -> dict | None:
    from apps.geo.currency import convert

    if not display_currency or display_currency == currency:
        return None
    converted = convert(amount, currency, display_currency)
    if converted is None:
        return None
    value, rate = converted
    return {"currency": display_currency, "price": str(value), "rate": str(rate)}
