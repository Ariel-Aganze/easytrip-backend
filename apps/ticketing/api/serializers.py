from __future__ import annotations

from rest_framework import serializers

from apps.geo.fields import LocalDateTimeField

from ..models import Ticket


class TicketSerializer(serializers.ModelSerializer):
    booking_reference = serializers.CharField(source="booking.reference", read_only=True)
    origin = serializers.CharField(source="trip.route.origin.name", read_only=True)
    destination = serializers.CharField(source="trip.route.destination.name", read_only=True)
    departure_datetime = serializers.DateTimeField(source="trip.departure_datetime", read_only=True)
    departure_local = LocalDateTimeField(source="trip")
    timezone = serializers.CharField(source="trip.route.origin.timezone", read_only=True)
    operator_name = serializers.CharField(source="trip.operator.display_name", read_only=True)
    vehicle = serializers.SerializerMethodField()
    amount = serializers.DecimalField(
        source="booking.unit_price", max_digits=10, decimal_places=2, read_only=True
    )
    currency = serializers.CharField(source="booking.currency.code", read_only=True)
    payment_status = serializers.SerializerMethodField()

    class Meta:
        model = Ticket
        fields = [
            "id",
            "ticket_number",
            "booking_reference",
            "origin",
            "destination",
            "departure_datetime",
            "departure_local",
            "timezone",
            "operator_name",
            "vehicle",
            "passenger_name",
            "seat_number",
            "amount",
            "currency",
            "payment_status",
            "status",
            "qr_token",
            "issued_at",
            "used_at",
        ]
        read_only_fields = fields

    def get_vehicle(self, obj) -> str:
        return f"{obj.trip.vehicle.brand} {obj.trip.vehicle.model_name}"

    def get_payment_status(self, obj) -> str:
        return "PAID" if obj.booking.status == "CONFIRMED" else obj.booking.status


class TicketManifestSerializer(serializers.ModelSerializer):
    checked_in = serializers.SerializerMethodField()

    class Meta:
        model = Ticket
        fields = [
            "ticket_number",
            "passenger_name",
            "seat_number",
            "status",
            "checked_in",
            "used_at",
        ]

    def get_checked_in(self, obj) -> bool:
        return obj.status == Ticket.Status.USED


class TicketValidateSerializer(serializers.Serializer):
    qr_token = serializers.CharField()
