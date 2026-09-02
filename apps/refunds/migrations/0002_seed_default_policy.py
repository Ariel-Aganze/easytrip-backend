from decimal import Decimal

from django.db import migrations


def seed(apps, schema_editor):
    Policy = apps.get_model("refunds", "CancellationPolicy")
    Tier = apps.get_model("refunds", "CancellationTier")
    policy, _ = Policy.objects.get_or_create(
        operator=None, name="Default policy", defaults={"is_active": True}
    )
    for hours, pct in [(24, Decimal("100.00")), (2, Decimal("50.00"))]:
        Tier.objects.get_or_create(
            policy=policy, min_hours_before=hours, defaults={"refund_percentage": pct}
        )


def unseed(apps, schema_editor):
    apps.get_model("refunds", "CancellationPolicy").objects.filter(operator__isnull=True).delete()


class Migration(migrations.Migration):
    dependencies = [("refunds", "0001_initial")]
    operations = [migrations.RunPython(seed, unseed)]
