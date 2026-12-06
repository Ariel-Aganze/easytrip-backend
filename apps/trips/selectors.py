from __future__ import annotations

from datetime import date

from django.db.models import F, QuerySet
from django.utils import timezone

from apps.geo.timezones import local_date
from apps.operators.selectors import get_operator_for_user

from .models import Trip

_SEARCH_RELATED = (
    "operator",
    "route",
    "route__origin",
    "route__origin__country",
    "route__destination",
    "vehicle",
    "vehicle__vehicle_type",
    "currency",
)


def trips_for_user(user) -> QuerySet[Trip]:
    operator = get_operator_for_user(user)
    if operator is None:
        return Trip.objects.none()
    return Trip.objects.filter(operator=operator).select_related(*_SEARCH_RELATED)


def published_trips() -> QuerySet[Trip]:
    return (
        Trip.objects.filter(status=Trip.Status.PUBLISHED)
        .select_related(*_SEARCH_RELATED)
        .prefetch_related("vehicle__seats")
    )


def search_trips(
    *, origin_id, destination_id, day: date, passengers: int = 1, ordering: str | None = None
) -> QuerySet[Trip]:
    qs = (
        Trip.objects.filter(
            status=Trip.Status.PUBLISHED,
            route__origin_id=origin_id,
            route__destination_id=destination_id,
            departure_datetime__gte=timezone.now(),
        )
        # `day` is the traveller's calendar day in the origin city, not UTC.
        .annotate(local_day=local_date())
        .filter(local_day=day)
        .select_related(*_SEARCH_RELATED)
        .annotate(available=F("total_seats") - F("seats_booked"))
        .filter(available__gte=passengers)
    )
    order_map = {
        "price": "price",
        "-price": "-price",
        "departure": "departure_datetime",
        "-departure": "-departure_datetime",
    }
    return qs.order_by(order_map.get(ordering or "", "departure_datetime"))
