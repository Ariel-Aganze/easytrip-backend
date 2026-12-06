# 📄 apps/notifications/signals.py   → NEW FILE
from django.dispatch import receiver

from apps.bookings.signals import booking_cancelled, booking_confirmed
from apps.geo.timezones import to_local

from .models import Event
from .services import dispatch


def _context(booking) -> dict:
    return {
        "reference": booking.reference,
        "route": f"{booking.trip.route.origin.name} → {booking.trip.route.destination.name}",
        # in the departure city's local time, as printed on the ticket
        "departure": to_local(
            booking.trip.departure_datetime, booking.trip.route.origin.timezone
        ).strftime("%Y-%m-%d %H:%M"),
        "seats": ", ".join(booking.passengers.values_list("seat_number", flat=True)),
        "amount": str(booking.ticket_total),
        "currency": booking.currency.code,
        "operator": booking.trip.operator.display_name,
    }


@receiver(booking_confirmed)
def _notify_confirmed(sender, booking, **kwargs):
    dispatch(
        user=booking.customer,
        event=Event.BOOKING_CONFIRMED,
        context=_context(booking),
        related_id=str(booking.id),
    )


@receiver(booking_cancelled)
def _notify_cancelled(sender, booking, **kwargs):
    dispatch(
        user=booking.customer,
        event=Event.BOOKING_CANCELLED,
        context=_context(booking),
        related_id=str(booking.id),
    )
