from __future__ import annotations

from django.template import Context, Template
from django.utils import timezone

from .channels import get_channel
from .models import (
    Channel,
    DeviceToken,
    Notification,
    NotificationPreference,
    NotificationTemplate,
)

_PREF_FIELD = {
    Channel.EMAIL: "email_enabled",
    Channel.SMS: "sms_enabled",
    Channel.WHATSAPP: "whatsapp_enabled",
    Channel.PUSH: "push_enabled",
}


def _preference(user) -> NotificationPreference:
    pref, _ = NotificationPreference.objects.get_or_create(user=user)
    return pref


def _template(event, channel, language) -> NotificationTemplate | None:
    return (
        NotificationTemplate.objects.filter(
            event=event, channel=channel, language=language, is_active=True
        ).first()
        or NotificationTemplate.objects.filter(
            event=event, channel=channel, language="en", is_active=True
        ).first()
    )


def _recipient_addresses(user, channel) -> list[str]:
    if channel == Channel.EMAIL:
        return [user.email] if user.email else []
    if channel in (Channel.SMS, Channel.WHATSAPP):
        return [user.phone_number] if user.phone_number else []
    if channel == Channel.PUSH:
        return list(
            DeviceToken.objects.filter(user=user, is_active=True).values_list("token", flat=True)
        )
    return []


def _render(text: str, context: dict) -> str:
    return Template(text).render(Context(context))


def _send(notification: Notification) -> Notification:
    channel = get_channel(notification.channel)
    notification.attempts += 1
    try:
        result = channel.send(
            to=notification.to_address, subject=notification.subject, body=notification.body
        )
    except Exception as exc:
        notification.status = Notification.Status.FAILED
        notification.failure_reason = str(exc)[:255]
        notification.save(update_fields=["status", "failure_reason", "attempts", "updated_at"])
        return notification

    notification.provider_reference = result.provider_reference
    if result.status == "SENT":
        notification.status = Notification.Status.SENT
        notification.sent_at = timezone.now()
        notification.failure_reason = ""
    else:
        notification.status = Notification.Status.FAILED
        notification.failure_reason = str(result.raw.get("error", ""))[:255]
    notification.save()
    return notification


def dispatch(*, user, event, context: dict, related_id: str | None = None) -> list[Notification]:
    if user is None:
        return []
    pref = _preference(user)
    sent = []
    for channel in Channel.values:
        if not getattr(pref, _PREF_FIELD[channel]):
            continue
        template = _template(event, channel, pref.language)
        if template is None:
            continue
        for address in _recipient_addresses(user, channel):
            dedupe = f"{event}:{related_id}:{channel}" if related_id else None
            if dedupe and channel == Channel.PUSH:
                dedupe = f"{dedupe}:{address[-16:]}"  # one push per device
            if dedupe and Notification.objects.filter(dedupe_key=dedupe).exists():
                continue
            notification = Notification.objects.create(
                user=user,
                event=event,
                channel=channel,
                to_address=address,
                subject=_render(template.subject, context),
                body=_render(template.body, context),
                dedupe_key=dedupe,
                metadata=context,
            )
            from apps.common.tasks import enqueue

            from .tasks import send_notification_task

            enqueue(send_notification_task, str(notification.id))
            sent.append(notification)
    return sent


def retry_failed_notifications() -> int:
    count = 0
    for notification in Notification.objects.filter(status=Notification.Status.FAILED):
        _send(notification)
        count += 1
    return count
