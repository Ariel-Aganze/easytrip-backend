from django.dispatch import receiver

from apps.bookings.signals import booking_cancelled, booking_confirmed

from . import services


@receiver(booking_confirmed)
def _issue_tickets(sender, booking, **kwargs):
    services.issue_tickets_for_booking(booking=booking)


@receiver(booking_cancelled)
def _cancel_tickets(sender, booking, **kwargs):
    services.cancel_tickets_for_booking(booking=booking)
