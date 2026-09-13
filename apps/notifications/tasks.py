from celery import shared_task


@shared_task
def send_notification_task(notification_id: str):
    from .models import Notification
    from .services import _send

    notification = Notification.objects.filter(id=notification_id).first()
    if notification is not None:
        _send(notification)


@shared_task
def retry_failed_notifications_task():
    from .services import retry_failed_notifications

    return retry_failed_notifications()
