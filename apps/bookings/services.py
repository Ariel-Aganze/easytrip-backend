from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, connection, transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.common.exceptions import ApplicationError
from apps.fleet.models import Vehicle
from apps.pricing.services import quote_trip
from apps.trips.models import Trip

from .locks import acquire_holds, held_by, is_held, release_holds
from .models import Booking, Passenger, SeatOccupancy
from .signals import booking_cancelled, booking_confirmed


def _next_reference() -> str:
    with connection.cursor() as cursor:
        cursor.execute("SELECT nextval('booking_ref_seq')")
        number = cursor.fetchone()[0]
    return f"BK-{number:06d}"


def trip_seat_labels(trip: Trip) -> list[str]:
    """The seat labels for a trip: real seat numbers, or synthetic 1..N."""
    seats = list(trip.vehicle.seats.filter(is_active=True).values_list("number", flat=True))
    return seats or [str(i) for i in range(1, trip.total_seats + 1)]


def _occupied_labels(trip: Trip) -> set[str]:
    return set(SeatOccupancy.objects.filter(trip=trip).values_list("seat_number", flat=True))


def _select_seat_labels(*, trip: Trip, passengers: list[dict], quantity: int) -> list[str]:
    all_labels = trip_seat_labels(trip)
    occupied = _occupied_labels(trip)
    free = [s for s in all_labels if s not in occupied and not is_held(trip.id, s)]

    wants_specific = (
        trip.vehicle.seat_selection_mode == Vehicle.SeatSelectionMode.FREE
        and trip.vehicle.seats.exists()
    )
    if wants_specific:
        requested = [p.get("seat_number") for p in passengers]
        if any(not s for s in requested):
            raise ApplicationError(_("Each passenger must select a seat for this trip."))
        if len(set(requested)) != len(requested):
            raise ApplicationError(_("The same seat was selected more than once."))
        for seat in requested:
            if seat not in all_labels:
                raise ApplicationError(
                    _("Seat %(seat)s does not exist on this vehicle.") % {"seat": seat}
                )
            if seat in occupied or is_held(trip.id, seat):
                raise ApplicationError(_("Seat %(seat)s is no longer available.") % {"seat": seat})
        return requested

    if len(free) < quantity:
        raise ApplicationError(_("Not enough seats available for this trip."))
    return free[:quantity]


def _display_snapshot(total, currency: str, display_currency: str | None) -> dict:
    from apps.geo.currency import convert

    if not display_currency or display_currency == currency:
        return {}
    converted = convert(total, currency, display_currency)
    if converted is None:
        return {}
    value, rate = converted
    return {"display_currency_id": display_currency, "display_total": value, "display_rate": rate}


@transaction.atomic
def create_booking(
    *,
    customer,
    trip: Trip,
    passengers: list[dict],
    contact_phone: str = "",
    display_currency: str | None = None,
) -> Booking:
    if trip.status != Trip.Status.PUBLISHED:
        raise ApplicationError(_("This trip is not open for booking."))
    if trip.departure_datetime <= timezone.now():
        raise ApplicationError(_("This trip has already departed."))

    quantity = len(passengers)
    if quantity < 1:
        raise ApplicationError(_("At least one passenger is required."))

    seat_labels = _select_seat_labels(trip=trip, passengers=passengers, quantity=quantity)
    reference = _next_reference()

    acquired, failed = acquire_holds(trip.id, seat_labels, reference, settings.BOOKING_HOLD_SECONDS)
    if failed is not None:
        raise ApplicationError(_("Seat %(failed)s is no longer available.") % {"failed": failed})

    try:
        quote = quote_trip(trip=trip, quantity=quantity)
        booking = Booking.objects.create(
            reference=reference,
            trip=trip,
            customer=customer,
            status=Booking.Status.PENDING,
            quantity=quantity,
            currency=trip.currency,
            unit_price=quote["unit_price"],
            ticket_total=quote["ticket_total"],
            commission_percentage=quote["commission_percentage"],
            commission_amount=quote["commission_amount"],
            operator_amount=quote["operator_amount"],
            contact_phone=contact_phone,
            hold_expires_at=timezone.now() + timedelta(seconds=settings.BOOKING_HOLD_SECONDS),
            **_display_snapshot(quote["ticket_total"], trip.currency_id, display_currency),
        )
        Passenger.objects.bulk_create(
            [
                Passenger(
                    booking=booking,
                    full_name=p["full_name"],
                    phone=p.get("phone", ""),
                    seat_number=seat,
                )
                # Fixed: Added strict=True to prevent silent iteration bugs 👇
                for p, seat in zip(passengers, seat_labels, strict=True)
            ]
        )
    except Exception:
        release_holds(trip.id, seat_labels, reference)  # don't leak holds on failure
        raise
    return booking


@transaction.atomic
def confirm_booking(*, booking: Booking) -> Booking:
    """Called by the payments layer on a successful payment."""
    if booking.status == Booking.Status.CONFIRMED:
        return booking  # idempotent
    if booking.status != Booking.Status.PENDING:
        raise ApplicationError(_("Only a pending booking can be confirmed."))

    trip = Trip.objects.select_for_update().get(pk=booking.trip_id)
    seats = list(booking.passengers.values_list("seat_number", flat=True))
    try:
        with transaction.atomic():  # savepoint: catch the unique-constraint race
            SeatOccupancy.objects.bulk_create(
                [SeatOccupancy(trip=trip, seat_number=s, booking=booking) for s in seats]
            )
    except IntegrityError:
        # Fixed: Appended 'from None' to clean up exception trace logs 👇
        raise ApplicationError(
            _("One or more seats were taken before payment completed.")
        ) from None

    trip.seats_booked = trip.seats_booked + len(seats)
    trip.save(update_fields=["seats_booked", "updated_at"])
    booking.status = Booking.Status.CONFIRMED
    booking.confirmed_at = timezone.now()
    booking.save(update_fields=["status", "confirmed_at", "updated_at"])
    release_holds(trip.id, seats, booking.reference)
    booking_confirmed.send(sender=Booking, booking=booking)
    return booking


@transaction.atomic
def cancel_booking(*, booking: Booking) -> Booking:
    if booking.status == Booking.Status.CANCELLED:
        return booking
    if booking.status not in (Booking.Status.PENDING, Booking.Status.CONFIRMED):
        raise ApplicationError(_("This booking cannot be cancelled."))

    seats = list(booking.passengers.values_list("seat_number", flat=True))
    if booking.status == Booking.Status.CONFIRMED:
        trip = Trip.objects.select_for_update().get(pk=booking.trip_id)
        SeatOccupancy.objects.filter(booking=booking).delete()
        trip.seats_booked = max(trip.seats_booked - len(seats), 0)
        trip.save(update_fields=["seats_booked", "updated_at"])
    else:
        release_holds(booking.trip_id, seats, booking.reference)

    booking.status = Booking.Status.CANCELLED
    booking.cancelled_at = timezone.now()
    booking.save(update_fields=["status", "cancelled_at", "updated_at"])
    # Money refunds are handled by the refunds step.
    booking_cancelled.send(sender=Booking, booking=booking)
    return booking


@transaction.atomic
def revive_expired_booking(*, booking: Booking) -> Booking:
    """A payment landed after the hold expired. If nobody else holds or has
    taken the seats, put the booking back to PENDING so it can be confirmed;
    otherwise raise, and the caller refunds the customer."""
    if booking.status != Booking.Status.EXPIRED:
        raise ApplicationError(_("Only an expired booking can be revived."))
    if booking.trip.status != Trip.Status.PUBLISHED:
        raise ApplicationError(_("This trip is no longer open for booking."))
    seats = list(booking.passengers.values_list("seat_number", flat=True))
    occupied = _occupied_labels(booking.trip)
    for seat in seats:
        if seat in occupied:
            raise ApplicationError(
                _("Seat %(seat)s was taken after the hold expired.") % {"seat": seat}
            )
        owner = held_by(booking.trip_id, seat)
        if owner and owner != booking.reference:
            raise ApplicationError(
                _("Seat %(seat)s is being booked by someone else.") % {"seat": seat}
            )
    booking.status = Booking.Status.PENDING
    booking.save(update_fields=["status", "updated_at"])
    return booking


@transaction.atomic
def expire_booking(*, booking: Booking) -> Booking:
    if booking.status != Booking.Status.PENDING:
        return booking
    seats = list(booking.passengers.values_list("seat_number", flat=True))
    release_holds(booking.trip_id, seats, booking.reference)
    booking.status = Booking.Status.EXPIRED
    booking.save(update_fields=["status", "updated_at"])
    return booking


def expire_stale_bookings() -> int:
    """Mark PENDING bookings whose hold window has passed as EXPIRED.
    (Redis already freed the seats via TTL; this cleans up the records.)"""
    stale = Booking.objects.filter(
        status=Booking.Status.PENDING, hold_expires_at__lt=timezone.now()
    )
    count = 0
    for booking in stale:
        expire_booking(booking=booking)
        count += 1
    return count
