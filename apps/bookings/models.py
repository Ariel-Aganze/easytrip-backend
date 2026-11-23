from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel


class Booking(BaseModel):
    """A reservation for one or more seats on a trip."""

    class Status(models.TextChoices):
        PENDING = "PENDING", _("Pending payment")
        CONFIRMED = "CONFIRMED", _("Confirmed")
        CANCELLED = "CANCELLED", _("Cancelled")
        EXPIRED = "EXPIRED", _("Expired")

    reference = models.CharField(max_length=16, unique=True)  # e.g. BK-001234
    trip = models.ForeignKey("trips.Trip", on_delete=models.PROTECT, related_name="bookings")
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="bookings"
    )
    status = models.CharField(
        max_length=12, choices=Status.choices, default=Status.PENDING, db_index=True
    )
    quantity = models.PositiveIntegerField()

    # Financial snapshot, frozen at booking time (see pricing.quote_trip).
    currency = models.ForeignKey("geo.Currency", on_delete=models.PROTECT, related_name="bookings")
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    ticket_total = models.DecimalField(max_digits=12, decimal_places=2)
    commission_percentage = models.DecimalField(max_digits=5, decimal_places=2)
    commission_amount = models.DecimalField(max_digits=12, decimal_places=2)
    operator_amount = models.DecimalField(max_digits=12, decimal_places=2)

    # What the customer was *shown* in their preferred currency (SRS §32);
    # they always pay ticket_total in `currency`. Null when not requested.
    display_currency = models.ForeignKey(
        "geo.Currency",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    display_total = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    display_rate = models.DecimalField(max_digits=18, decimal_places=8, null=True, blank=True)

    contact_phone = models.CharField(max_length=16, blank=True)
    hold_expires_at = models.DateTimeField(null=True, blank=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "hold_expires_at"])]

    def __str__(self) -> str:
        return f"{self.reference} [{self.status}]"


class Passenger(BaseModel):
    """One passenger on a booking, holding one seat label."""

    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="passengers")
    full_name = models.CharField(max_length=255)
    phone = models.CharField(max_length=16, blank=True)
    seat_number = models.CharField(max_length=8)

    def __str__(self) -> str:
        return f"{self.full_name} (seat {self.seat_number})"


class SeatOccupancy(BaseModel):
    """Authoritative record of a CONFIRMED seat. Unique (trip, seat) makes
    double-confirmation impossible at the database level."""

    trip = models.ForeignKey(
        "trips.Trip", on_delete=models.CASCADE, related_name="seat_occupancies"
    )
    seat_number = models.CharField(max_length=8)
    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="seat_occupancies")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["trip", "seat_number"], name="uq_seat_occupancy_trip_seat"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.trip_id}:{self.seat_number}"
