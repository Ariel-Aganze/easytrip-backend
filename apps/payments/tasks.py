from celery import shared_task


@shared_task
def initiate_payout_task(booking_id: str):
    from apps.bookings.models import Booking

    from .services import initiate_payout

    booking = Booking.objects.filter(id=booking_id).first()
    if booking is not None:
        initiate_payout(booking=booking)


@shared_task
def retry_failed_payouts_task():
    from .services import retry_failed_payouts

    return retry_failed_payouts()


@shared_task
def reconcile_payouts_task():
    from .services import reconcile_payouts

    return reconcile_payouts()


@shared_task
def reconcile_pending_payments_task():
    from .services import reconcile_pending_payments

    return reconcile_pending_payments()
