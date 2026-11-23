from celery import shared_task


@shared_task
def complete_finished_trips_task():
    from .services import complete_finished_trips

    return complete_finished_trips()
