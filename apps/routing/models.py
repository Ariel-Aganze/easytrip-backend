from __future__ import annotations

from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel


class Route(BaseModel):
    """A reusable origin -> destination path owned by an operator.

    A route is not a journey. It becomes bookable only when a Trip (Step 7)
    schedules it on a date with a vehicle and a price.
    """

    operator = models.ForeignKey(
        "operators.Operator", on_delete=models.CASCADE, related_name="routes"
    )
    origin = models.ForeignKey("geo.City", on_delete=models.PROTECT, related_name="routes_from")
    destination = models.ForeignKey("geo.City", on_delete=models.PROTECT, related_name="routes_to")
    name = models.CharField(
        max_length=128, blank=True, help_text=_("Optional label; auto-derived if empty.")
    )
    distance_km = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    estimated_duration_minutes = models.PositiveIntegerField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["origin__name", "destination__name"]
        constraints = [
            models.UniqueConstraint(
                fields=["operator", "origin", "destination"],
                name="uq_route_operator_origin_destination",
            ),
            models.CheckConstraint(
                condition=~models.Q(origin=models.F("destination")),
                name="ck_route_distinct_endpoints",
            ),
        ]

    def __str__(self) -> str:
        return self.name or f"{self.origin.name} → {self.destination.name}"
