from __future__ import annotations

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.common.exceptions import ApplicationError
from apps.fleet.models import Vehicle

from .models import Trip


def _check_ownership(*, operator, route, vehicle, driver=None) -> None:
    if route.operator_id != operator.id:
        raise ApplicationError(_("Route does not belong to your operator."))
    if vehicle.operator_id != operator.id:
        raise ApplicationError(_("Vehicle does not belong to your operator."))
    if driver is not None:
        if driver.operator_id != operator.id:
            raise ApplicationError(_("Driver does not belong to your operator."))
        if driver.status != driver.Status.ACTIVE:
            raise ApplicationError(_("This driver is inactive."))


@transaction.atomic
def create_trip(
    *,
    operator,
    route,
    vehicle,
    departure_datetime,
    price,
    currency,
    arrival_datetime=None,
    driver=None,
) -> Trip:
    _check_ownership(operator=operator, route=route, vehicle=vehicle, driver=driver)
    if departure_datetime <= timezone.now():
        raise ApplicationError(_("Departure must be in the future."))
    if arrival_datetime and arrival_datetime <= departure_datetime:
        raise ApplicationError(_("Arrival must be after departure."))
    return Trip.objects.create(
        operator=operator,
        route=route,
        vehicle=vehicle,
        driver=driver,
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
        raise ApplicationError(_("Only a draft trip can be edited."))
    route = fields.get("route", trip.route)
    vehicle = fields.get("vehicle", trip.vehicle)
    driver = fields.get("driver", trip.driver)
    _check_ownership(operator=trip.operator, route=route, vehicle=vehicle, driver=driver)
    for key, value in fields.items():
        setattr(trip, key, value)
    trip.total_seats = trip.vehicle.capacity  # keep in sync while draft
    trip.save()
    return trip


@transaction.atomic
def publish_trip(*, trip: Trip) -> Trip:
    if trip.status != Trip.Status.DRAFT:
        raise ApplicationError(_("Only a draft trip can be published."))
    if not trip.operator.can_sell:
        raise ApplicationError(_("Your operator account is not approved to publish trips."))
    if trip.vehicle.status != Vehicle.Status.ACTIVE:
        raise ApplicationError(_("The vehicle must be active to publish."))
    if settings.REQUIRE_VEHICLE_VERIFICATION and not trip.vehicle.is_verified:
        raise ApplicationError(_("The vehicle must be verified by EASYTRIP before publishing."))
    if not trip.route.is_active:
        raise ApplicationError(_("The route is not active."))
    if trip.departure_datetime <= timezone.now():
        raise ApplicationError(_("Departure must be in the future."))
    trip.total_seats = trip.vehicle.capacity
    if trip.total_seats <= 0:
        raise ApplicationError(_("The vehicle has no capacity configured."))
    trip.status = Trip.Status.PUBLISHED
    trip.published_at = timezone.now()
    trip.save(update_fields=["total_seats", "status", "published_at", "updated_at"])
    return trip


@transaction.atomic
def assign_driver(*, trip: Trip, driver) -> Trip:
    """Assign/replace the driver on a draft or published trip (drivers change
    last-minute, unlike route/vehicle which are frozen once published)."""
    if trip.status not in (Trip.Status.DRAFT, Trip.Status.PUBLISHED):
        raise ApplicationError(_("Drivers can only be assigned to draft or published trips."))
    _check_ownership(operator=trip.operator, route=trip.route, vehicle=trip.vehicle, driver=driver)
    trip.driver = driver
    trip.save(update_fields=["driver", "updated_at"])
    return trip


@transaction.atomic
def unpublish_trip(*, trip: Trip) -> Trip:
    if trip.status != Trip.Status.PUBLISHED:
        raise ApplicationError(_("Only a published trip can be unpublished."))
    if trip.seats_booked > 0:
        raise ApplicationError(_("Cannot unpublish a trip that already has bookings."))
    trip.status = Trip.Status.DRAFT
    trip.published_at = None
    trip.save(update_fields=["status", "published_at", "updated_at"])
    return trip


@transaction.atomic
def cancel_trip(*, trip: Trip, reason: str = "Trip cancelled by the operator", actor=None) -> Trip:
    """Cancel a trip and make every traveller whole: confirmed bookings get a
    full refund (regardless of the cancellation policy), pending ones are
    cancelled so their seats are released. A payment that lands later for a
    cancelled booking is refunded automatically by the payments layer."""
    from apps.bookings.models import Booking
    from apps.bookings.services import cancel_booking
    from apps.refunds.services import refund_full

    trip = Trip.objects.select_for_update().get(pk=trip.pk)
    if trip.status in (Trip.Status.CANCELLED, Trip.Status.COMPLETED):
        raise ApplicationError(_("This trip is already closed."))
    trip.status = Trip.Status.CANCELLED
    trip.save(update_fields=["status", "updated_at"])

    for booking in Booking.objects.filter(trip=trip, status=Booking.Status.CONFIRMED):
        refund_full(booking=booking, reason=reason)
    for booking in Booking.objects.filter(trip=trip, status=Booking.Status.PENDING):
        cancel_booking(booking=booking)
    from apps.audit.services import audit

    audit(action="trip.cancel", actor=actor, target=trip, reason=reason)
    return trip


@transaction.atomic
def complete_trip(*, trip: Trip) -> Trip:
    """Close a trip after it ran. Tickets never scanned become NO_SHOW."""
    from apps.ticketing.services import mark_no_shows

    if trip.status != Trip.Status.PUBLISHED:
        raise ApplicationError(_("Only a published trip can be completed."))
    trip.status = Trip.Status.COMPLETED
    trip.save(update_fields=["status", "updated_at"])
    mark_no_shows(trip=trip)
    return trip


def complete_finished_trips() -> int:
    """Periodic: complete published trips whose arrival (or departure plus the
    route's estimated duration) is more than TRIP_COMPLETE_GRACE_HOURS ago."""
    from datetime import timedelta

    from django.conf import settings

    now = timezone.now()
    grace = timedelta(hours=settings.TRIP_COMPLETE_GRACE_HOURS)
    count = 0
    candidates = Trip.objects.filter(
        status=Trip.Status.PUBLISHED, departure_datetime__lte=now - grace
    ).select_related("route")
    for trip in candidates:
        end = trip.arrival_datetime or trip.departure_datetime + timedelta(
            minutes=trip.route.estimated_duration_minutes or 0
        )
        if end + grace <= now:
            complete_trip(trip=trip)
            count += 1
    return count
