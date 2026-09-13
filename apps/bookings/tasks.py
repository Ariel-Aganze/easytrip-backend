from celery import shared_task


@shared_task
def expire_stale_bookings_task():
    from .services import expire_stale_bookings

    return expire_stale_bookings()
