from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel


class Ticket(BaseModel):
    """One e-ticket per passenger/seat. Single-use at boarding."""

    class Status(models.TextChoices):
        VALID = "VALID", _("Valid")
        USED = "USED", _("Used / boarded")
        CANCELLED = "CANCELLED", _("Cancelled")
        NO_SHOW = "NO_SHOW", _("No-show")  # trip completed, never scanned

    ticket_number = models.CharField(max_length=16, unique=True)
    booking = models.ForeignKey(
        "bookings.Booking", on_delete=models.PROTECT, related_name="tickets"
    )
    trip = models.ForeignKey("trips.Trip", on_delete=models.PROTECT, related_name="tickets")
    passenger = models.OneToOneField(
        "bookings.Passenger", on_delete=models.CASCADE, related_name="ticket"
    )

    # Immutable snapshot printed on the ticket
    passenger_name = models.CharField(max_length=255)
    seat_number = models.CharField(max_length=8)

    qr_token = models.CharField(max_length=64, unique=True)  # unguessable value inside the QR
    status = models.CharField(
        max_length=12, choices=Status.choices, default=Status.VALID, db_index=True
    )
    issued_at = models.DateTimeField(default=timezone.now)
    used_at = models.DateTimeField(null=True, blank=True)
    checked_in_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="tickets_checked_in",
    )

    class Meta:
        ordering = ["-issued_at"]
        indexes = [models.Index(fields=["trip", "status"])]

    def __str__(self) -> str:
        return f"{self.ticket_number} [{self.status}]"
