from __future__ import annotations

from django.db import transaction
from django.utils import timezone

from apps.common.exceptions import ApplicationError
from apps.fleet.models import Vehicle

from .models import Trip


def _check_ownership(*, operator, route, vehicle) -> None:
    if route.operator_id != operator.id:
        raise ApplicationError("Route does not belong to your operator.")
    if vehicle.operator_id != operator.id:
        raise ApplicationError("Vehicle does not belong to your operator.")


@transaction.atomic
def create_trip(
    *, operator, route, vehicle, departure_datetime, price, currency, arrival_datetime=None
) -> Trip:
    _check_ownership(operator=operator, route=route, vehicle=vehicle)
    if departure_datetime <= timezone.now():
        raise ApplicationError("Departure must be in the future.")
    if arrival_datetime and arrival_datetime <= departure_datetime:
        raise ApplicationError("Arrival must be after departure.")
    return Trip.objects.create(
        operator=operator,
        route=route,
        vehicle=vehicle,
        departure_datetime=departure_datetime,
        arrival_datetime=arrival_datetime,
        price=price,
        currency=currency,
        total_seats=vehicle.capacity,
        status=Trip.Status.DRAFT,
    )


@transaction.atomic
def update_trip(*, trip: Trip, **fields) -> Trip:
    if trip.status != Trip.Status.DRAFT:
        raise ApplicationError("Only a draft trip can be edited.")
    route = fields.get("route", trip.route)
    vehicle = fields.get("vehicle", trip.vehicle)
    _check_ownership(operator=trip.operator, route=route, vehicle=vehicle)
    for key, value in fields.items():
        setattr(trip, key, value)
    trip.total_seats = trip.vehicle.capacity  # keep in sync while draft
    trip.save()
    return trip


@transaction.atomic
def publish_trip(*, trip: Trip) -> Trip:
    if trip.status != Trip.Status.DRAFT:
        raise ApplicationError("Only a draft trip can be published.")
    if not trip.operator.can_sell:
        raise ApplicationError("Your operator account is not approved to publish trips.")
    if trip.vehicle.status != Vehicle.Status.ACTIVE:
        raise ApplicationError("The vehicle must be active to publish.")
    if not trip.route.is_active:
        raise ApplicationError("The route is not active.")
    if trip.departure_datetime <= timezone.now():
        raise ApplicationError("Departure must be in the future.")
    trip.total_seats = trip.vehicle.capacity
    if trip.total_seats <= 0:
        raise ApplicationError("The vehicle has no capacity configured.")
    trip.status = Trip.Status.PUBLISHED
    trip.published_at = timezone.now()
    trip.save(update_fields=["total_seats", "status", "published_at", "updated_at"])
    return trip


@transaction.atomic
def unpublish_trip(*, trip: Trip) -> Trip:
    if trip.status != Trip.Status.PUBLISHED:
        raise ApplicationError("Only a published trip can be unpublished.")
    if trip.seats_booked > 0:
        raise ApplicationError("Cannot unpublish a trip that already has bookings.")
    trip.status = Trip.Status.DRAFT
    trip.published_at = None
    trip.save(update_fields=["status", "published_at", "updated_at"])
    return trip


@transaction.atomic
def cancel_trip(*, trip: Trip) -> Trip:
    if trip.status in (Trip.Status.CANCELLED, Trip.Status.COMPLETED):
        raise ApplicationError("This trip is already closed.")
    trip.status = Trip.Status.CANCELLED
    trip.save(update_fields=["status", "updated_at"])
    # Refunds for any existing bookings are handled in the refunds step.
    return trip


@transaction.atomic
def complete_trip(*, trip: Trip) -> Trip:
    if trip.status != Trip.Status.PUBLISHED:
        raise ApplicationError("Only a published trip can be completed.")
    trip.status = Trip.Status.COMPLETED
    trip.save(update_fields=["status", "updated_at"])
    return trip
