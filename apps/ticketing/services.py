from __future__ import annotations

import secrets

from django.db import connection, transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.bookings.models import Booking
from apps.common.exceptions import ApplicationError
from apps.operators.selectors import get_operator_for_user, is_active_agent_of
from apps.trips.models import Trip

from .models import Ticket


def _ticket_number() -> str:
    with connection.cursor() as cursor:
        cursor.execute("SELECT nextval('ticket_number_seq')")
        return f"TKT-{cursor.fetchone()[0]:06d}"


def issue_tickets_for_booking(*, booking: Booking) -> list[Ticket]:
    if booking.status != Booking.Status.CONFIRMED:
        return []
    already = set(Ticket.objects.filter(booking=booking).values_list("passenger_id", flat=True))
    created = []
    for passenger in booking.passengers.all():
        if passenger.id in already:
            continue
        created.append(
            Ticket.objects.create(
                ticket_number=_ticket_number(),
                booking=booking,
                trip=booking.trip,
                passenger=passenger,
                passenger_name=passenger.full_name,
                seat_number=passenger.seat_number,
                qr_token=secrets.token_urlsafe(32),
            )
        )
    return created


def cancel_tickets_for_booking(*, booking: Booking) -> None:
    booking.tickets.exclude(status=Ticket.Status.USED).update(status=Ticket.Status.CANCELLED)


def mark_no_shows(*, trip: Trip) -> int:
    """After a trip runs, tickets that were never scanned become NO_SHOW."""
    return Ticket.objects.filter(trip=trip, status=Ticket.Status.VALID).update(
        status=Ticket.Status.NO_SHOW, updated_at=timezone.now()
    )


def _ensure_can_scan(*, ticket: Ticket, user) -> None:
    if user.is_superuser or user.role == "ADMIN":
        return
    operator = get_operator_for_user(user)
    if operator and operator.id == ticket.trip.operator_id:
        return
    if is_active_agent_of(user, ticket.trip.operator_id):
        return
    raise ApplicationError(_("You are not allowed to check in this ticket."))


@transaction.atomic
def validate_ticket(*, qr_token: str, scanned_by) -> Ticket:
    ticket = (
        Ticket.objects.select_for_update()
        .select_related("trip", "trip__operator", "booking")
        .filter(qr_token=qr_token)
        .first()
    )
    if ticket is None:
        raise ApplicationError(_("Ticket not found."))

    _ensure_can_scan(ticket=ticket, user=scanned_by)

    if ticket.status == Ticket.Status.USED:
        raise ApplicationError(_("This ticket has already been used."))
    if ticket.status == Ticket.Status.CANCELLED:
        raise ApplicationError(_("This ticket has been cancelled."))
    if ticket.booking.status != Booking.Status.CONFIRMED:
        raise ApplicationError(_("The booking for this ticket is not confirmed."))
    if ticket.trip.status == Trip.Status.CANCELLED:
        raise ApplicationError(_("This trip has been cancelled."))

    ticket.status = Ticket.Status.USED
    ticket.used_at = timezone.now()
    ticket.checked_in_by = scanned_by
    ticket.save(update_fields=["status", "used_at", "checked_in_by", "updated_at"])
    return ticket
