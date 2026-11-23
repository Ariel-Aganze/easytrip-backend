from __future__ import annotations

from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel


class Trip(BaseModel):
    """A scheduled, bookable journey: one route on one date with one vehicle."""

    class Status(models.TextChoices):
        DRAFT = "DRAFT", _("Draft")
        PUBLISHED = "PUBLISHED", _("Published")
        CANCELLED = "CANCELLED", _("Cancelled")
        COMPLETED = "COMPLETED", _("Completed")

    operator = models.ForeignKey(
        "operators.Operator", on_delete=models.CASCADE, related_name="trips"
    )
    route = models.ForeignKey("routing.Route", on_delete=models.PROTECT, related_name="trips")
    vehicle = models.ForeignKey("fleet.Vehicle", on_delete=models.PROTECT, related_name="trips")
    driver = models.ForeignKey(
        "fleet.Driver",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="trips",
    )

    departure_datetime = models.DateTimeField()
    arrival_datetime = models.DateTimeField(null=True, blank=True)

    price = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.ForeignKey("geo.Currency", on_delete=models.PROTECT, related_name="trips")

    status = models.CharField(
        max_length=12, choices=Status.choices, default=Status.DRAFT, db_index=True
    )
    total_seats = models.PositiveIntegerField(default=0)  # snapshot of capacity at publish
    seats_booked = models.PositiveIntegerField(default=0)  # maintained by the bookings service
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["departure_datetime"]
        indexes = [
            models.Index(fields=["status", "departure_datetime"]),
            models.Index(fields=["route", "departure_datetime"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(price__gte=0), name="ck_trip_price_non_negative"
            ),
            models.CheckConstraint(
                condition=models.Q(arrival_datetime__isnull=True)
                | models.Q(arrival_datetime__gt=models.F("departure_datetime")),
                name="ck_trip_arrival_after_departure",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.route} @ {self.departure_datetime:%Y-%m-%d %H:%M} [{self.status}]"

    @property
    def seats_available(self) -> int:
        return max(self.total_seats - self.seats_booked, 0)

    @property
    def duration_minutes(self) -> int | None:
        if self.arrival_datetime:
            return int((self.arrival_datetime - self.departure_datetime).total_seconds() // 60)
        return self.route.estimated_duration_minutes

    @property
    def is_bookable(self) -> bool:
        from django.utils import timezone

        return (
            self.status == self.Status.PUBLISHED
            and self.departure_datetime > timezone.now()
            and self.seats_available > 0
        )
