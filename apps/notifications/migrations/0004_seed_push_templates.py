from django.db import migrations

# event, lang, title (subject), body - short enough for a phone notification.
PUSH = [
    (
        "BOOKING_CONFIRMED",
        "en",
        "Booking confirmed",
        "{{ route }} · {{ departure }} · seat {{ seats }}. Your e-ticket is ready.",
    ),
    (
        "BOOKING_CONFIRMED",
        "fr",
        "Réservation confirmée",
        "{{ route }} · {{ departure }} · siège {{ seats }}. Votre billet est prêt.",
    ),
    (
        "BOOKING_CANCELLED",
        "en",
        "Booking cancelled",
        "Booking {{ reference }} ({{ route }}) was cancelled.",
    ),
    (
        "BOOKING_CANCELLED",
        "fr",
        "Réservation annulée",
        "La réservation {{ reference }} ({{ route }}) a été annulée.",
    ),
]


def seed(apps, schema_editor):
    Template = apps.get_model("notifications", "NotificationTemplate")
    for event, lang, subject, body in PUSH:
        Template.objects.update_or_create(
            event=event,
            channel="PUSH",
            language=lang,
            defaults={"subject": subject, "body": body, "is_active": True},
        )


def unseed(apps, schema_editor):
    apps.get_model("notifications", "NotificationTemplate").objects.filter(channel="PUSH").delete()


class Migration(migrations.Migration):
    dependencies = [("notifications", "0003_devicetoken")]
    operations = [migrations.RunPython(seed, unseed)]
