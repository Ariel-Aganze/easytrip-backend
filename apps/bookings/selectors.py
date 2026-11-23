from __future__ import annotations

from django.db.models import QuerySet

from apps.trips.models import Trip

from .locks import is_held
from .models import Booking, SeatOccupancy
from .services import trip_seat_labels


def bookings_for_user(user) -> QuerySet[Booking]:
    return (
        Booking.objects.filter(customer=user)
        .select_related(
            "trip__route__origin", "trip__route__destination", "trip__operator", "currency"
        )
        .prefetch_related("passengers", "refunds")
    )


def trip_seat_map(trip: Trip) -> list[dict]:
    occupied = set(SeatOccupancy.objects.filter(trip=trip).values_list("seat_number", flat=True))
    rows = []
    for label in trip_seat_labels(trip):
        if label in occupied:
            state = "OCCUPIED"
        elif is_held(trip.id, label):
            state = "HELD"
        else:
            state = "AVAILABLE"
        rows.append({"seat_number": label, "state": state})
    return rows


def operator_bookings(operator) -> QuerySet[Booking]:
    """Every booking on the operator's trips, with what the operator
    serializer needs prefetched (no N+1)."""
    return (
        Booking.objects.filter(trip__operator=operator)
        .select_related("trip__route__origin", "trip__route__destination", "currency")
        .prefetch_related("passengers", "tickets", "payments", "refunds")
        .order_by("-created_at")
    )
