from __future__ import annotations

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.common.models import BaseModel

_SCORE = [MinValueValidator(1), MaxValueValidator(5)]


class Review(BaseModel):
    """A traveller's post-trip review of an operator."""

    booking = models.OneToOneField(
        "bookings.Booking", on_delete=models.PROTECT, related_name="review"
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="reviews"
    )
    operator = models.ForeignKey(
        "operators.Operator", on_delete=models.CASCADE, related_name="reviews"
    )
    trip = models.ForeignKey("trips.Trip", on_delete=models.PROTECT, related_name="reviews")

    overall_rating = models.PositiveSmallIntegerField(validators=_SCORE)
    punctuality_rating = models.PositiveSmallIntegerField(null=True, blank=True, validators=_SCORE)
    service_rating = models.PositiveSmallIntegerField(null=True, blank=True, validators=_SCORE)
    vehicle_rating = models.PositiveSmallIntegerField(null=True, blank=True, validators=_SCORE)
    comment = models.TextField(blank=True)
    is_published = models.BooleanField(default=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(overall_rating__gte=1) & models.Q(overall_rating__lte=5),
                name="ck_review_overall_1_5",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.operator_id}: {self.overall_rating}/5"


class OperatorRating(BaseModel):
    """Denormalised aggregate, recomputed from published reviews."""

    operator = models.OneToOneField(
        "operators.Operator", on_delete=models.CASCADE, related_name="rating"
    )
    average = models.DecimalField(max_digits=3, decimal_places=2, default=0)
    count = models.PositiveIntegerField(default=0)

    def __str__(self) -> str:
        return f"{self.operator_id}: {self.average} ({self.count})"
