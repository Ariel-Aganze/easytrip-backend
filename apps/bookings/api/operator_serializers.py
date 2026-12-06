from __future__ import annotations

from rest_framework import serializers

from apps.geo.fields import LocalDateTimeField

from ..models import Booking


class OperatorBookingSerializer(serializers.ModelSerializer):
    """A booking as the operator sees it. A booking can carry several
    passengers; the flat passenger_* / seat_number / ticket_number fields
    summarise them (comma-joined) and `passengers` has the full list."""

    passenger_name = serializers.SerializerMethodField()
    passenger_phone = serializers.SerializerMethodField()
    seat_number = serializers.SerializerMethodField()
    ticket_number = serializers.SerializerMethodField()
    amount = serializers.DecimalField(source="ticket_total", max_digits=12, decimal_places=2)
    currency = serializers.CharField(source="currency.code")
    payment_status = serializers.SerializerMethodField()
    trip_label = serializers.SerializerMethodField()
    departure_datetime = serializers.DateTimeField(source="trip.departure_datetime")
    departure_local = LocalDateTimeField(source="trip")
    timezone = serializers.CharField(source="trip.route.origin.timezone")
    passengers = serializers.SerializerMethodField()

    class Meta:
        model = Booking
        fields = [
            "id",
            "reference",
            "trip",
            "trip_label",
            "departure_datetime",
            "departure_local",
            "timezone",
            "passenger_name",
            "passenger_phone",
            "seat_number",
            "quantity",
            "passengers",
            "amount",
            "commission_amount",
            "operator_amount",
            "currency",
            "status",
            "payment_status",
            "ticket_number",
            "created_at",
            "confirmed_at",
            "cancelled_at",
        ]
        read_only_fields = fields

    # All of these read prefetched relations (see selectors.operator_bookings).
    def _passengers(self, obj):
        return list(obj.passengers.all())

    def get_passenger_name(self, obj) -> str:
        return ", ".join(p.full_name for p in self._passengers(obj))

    def get_passenger_phone(self, obj) -> str:
        if obj.contact_phone:
            return obj.contact_phone
        return next((p.phone for p in self._passengers(obj) if p.phone), "")

    def get_seat_number(self, obj) -> str | None:
        seats = [p.seat_number for p in self._passengers(obj) if p.seat_number]
        return ", ".join(seats) or None

    def get_ticket_number(self, obj) -> str | None:
        numbers = sorted(t.ticket_number for t in obj.tickets.all())
        return ", ".join(numbers) or None

    def get_payment_status(self, obj) -> str:
        """SUCCESS | REFUNDED | FAILED | PENDING, from the customer's point of view."""
        if any(r.status == "SUCCESS" and r.refund_amount > 0 for r in obj.refunds.all()):
            return "REFUNDED"
        payments = sorted(obj.payments.all(), key=lambda p: p.created_at)
        if any(p.status == "SUCCESS" for p in payments):
            return "SUCCESS"
        if payments and payments[-1].status == "FAILED":
            return "FAILED"
        return "PENDING"

    def get_trip_label(self, obj) -> str:
        route = obj.trip.route
        return f"{route.origin.name} → {route.destination.name}"

    def get_passengers(self, obj) -> list[dict]:
        tickets = {t.passenger_id: t for t in obj.tickets.all()}
        return [
            {
                "full_name": p.full_name,
                "phone": p.phone,
                "seat_number": p.seat_number,
                "ticket_number": tickets[p.id].ticket_number if p.id in tickets else None,
                "ticket_status": tickets[p.id].status if p.id in tickets else None,
            }
            for p in self._passengers(obj)
        ]
