from django.db import migrations

TEMPLATES = [
    # event, channel, lang, subject, body
    (
        "BOOKING_CONFIRMED",
        "EMAIL",
        "en",
        "Booking {{ reference }} confirmed",
        "Your booking {{ reference }} ({{ route }}) on {{ departure }} is confirmed. "
        "Seat(s): {{ seats }}. Paid: {{ amount }} {{ currency }}. Operator: {{ operator }}.",
    ),
    (
        "BOOKING_CONFIRMED",
        "EMAIL",
        "fr",
        "Réservation {{ reference }} confirmée",
        "Votre réservation {{ reference }} ({{ route }}) le {{ departure }} est confirmée. "
        "Siège(s) : {{ seats }}. Payé : {{ amount }} {{ currency }}. Transporteur : {{ operator }}.",
    ),
    (
        "BOOKING_CONFIRMED",
        "SMS",
        "en",
        "",
        "EASYTRIP: booking {{ reference }} confirmed. {{ route }} {{ departure }}, seat {{ seats }}.",
    ),
    (
        "BOOKING_CONFIRMED",
        "SMS",
        "fr",
        "",
        "EASYTRIP : réservation {{ reference }} confirmée. {{ route }} {{ departure }}, siège {{ seats }}.",
    ),
    (
        "BOOKING_CANCELLED",
        "EMAIL",
        "en",
        "Booking {{ reference }} cancelled",
        "Your booking {{ reference }} ({{ route }}) has been cancelled.",
    ),
    (
        "BOOKING_CANCELLED",
        "EMAIL",
        "fr",
        "Réservation {{ reference }} annulée",
        "Votre réservation {{ reference }} ({{ route }}) a été annulée.",
    ),
    ("BOOKING_CANCELLED", "SMS", "en", "", "EASYTRIP: booking {{ reference }} cancelled."),
    ("BOOKING_CANCELLED", "SMS", "fr", "", "EASYTRIP : réservation {{ reference }} annulée."),
]


def seed(apps, schema_editor):
    Template = apps.get_model("notifications", "NotificationTemplate")
    for event, channel, lang, subject, body in TEMPLATES:
        Template.objects.update_or_create(
            event=event,
            channel=channel,
            language=lang,
            defaults={"subject": subject, "body": body, "is_active": True},
        )


def unseed(apps, schema_editor):
    apps.get_model("notifications", "NotificationTemplate").objects.all().delete()


class Migration(migrations.Migration):
    dependencies = [("notifications", "0001_initial")]
    operations = [migrations.RunPython(seed, unseed)]
