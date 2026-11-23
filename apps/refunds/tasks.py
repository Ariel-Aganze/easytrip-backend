from celery import shared_task


@shared_task
def retry_failed_refunds_task():
    from .services import retry_failed_refunds

    return retry_failed_refunds()
