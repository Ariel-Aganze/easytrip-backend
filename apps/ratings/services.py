from __future__ import annotations

from decimal import Decimal

from django.db import transaction
from django.db.models import Avg, Count
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.bookings.models import Booking
from apps.common.exceptions import ApplicationError

from .models import OperatorRating, Review


def recompute_operator_rating(operator_id) -> None:
    agg = Review.objects.filter(operator_id=operator_id, is_published=True).aggregate(
        avg=Avg("overall_rating"), n=Count("id")
    )
    average = Decimal(str(agg["avg"] or 0)).quantize(Decimal("0.01"))
    OperatorRating.objects.update_or_create(
        operator_id=operator_id, defaults={"average": average, "count": agg["n"]}
    )


@transaction.atomic
def create_review(
    *,
    customer,
    booking: Booking,
    overall_rating,
    punctuality_rating=None,
    service_rating=None,
    vehicle_rating=None,
    comment="",
) -> Review:
    if booking.customer_id != customer.id:
        raise ApplicationError(_("You can only review your own booking."))
    if booking.status != Booking.Status.CONFIRMED:
        raise ApplicationError(_("Only a confirmed booking can be reviewed."))
    if booking.trip.departure_datetime > timezone.now():
        raise ApplicationError(_("You can review a trip only after it has departed."))
    if Review.objects.filter(booking=booking).exists():
        raise ApplicationError(_("You have already reviewed this trip."))
    return Review.objects.create(
        booking=booking,
        customer=customer,
        operator=booking.trip.operator,
        trip=booking.trip,
        overall_rating=overall_rating,
        punctuality_rating=punctuality_rating,
        service_rating=service_rating,
        vehicle_rating=vehicle_rating,
        comment=comment,
    )
