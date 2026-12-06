from __future__ import annotations

from django.db import transaction
from django.utils.translation import gettext as _

from apps.common.exceptions import ApplicationError

from .models import Route


@transaction.atomic
def create_route(
    *,
    operator,
    origin,
    destination,
    name="",
    distance_km=None,
    estimated_duration_minutes=None,
    is_active=True,
) -> Route:
    if Route.objects.filter(operator=operator, origin=origin, destination=destination).exists():
        raise ApplicationError(_("You already have a route for this origin and destination."))
    return Route.objects.create(
        operator=operator,
        origin=origin,
        destination=destination,
        name=name,
        distance_km=distance_km,
        estimated_duration_minutes=estimated_duration_minutes,
        is_active=is_active,
    )


@transaction.atomic
def update_route(*, route: Route, **fields) -> Route:
    origin = fields.get("origin", route.origin)
    destination = fields.get("destination", route.destination)
    clash = (
        Route.objects.filter(operator=route.operator, origin=origin, destination=destination)
        .exclude(pk=route.pk)
        .exists()
    )
    if clash:
        raise ApplicationError(_("You already have a route for this origin and destination."))
    for key, value in fields.items():
        setattr(route, key, value)
    route.save()
    return route
