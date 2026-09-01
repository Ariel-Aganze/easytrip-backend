from decimal import Decimal

from django.db import migrations


def seed(apps, schema_editor):
    CommissionRule = apps.get_model("pricing", "CommissionRule")
    CommissionRule.objects.update_or_create(
        scope_type="GLOBAL",
        defaults={
            "percentage": Decimal("10.00"),
            "is_active": True,
            "description": "Platform default commission",
        },
    )


def unseed(apps, schema_editor):
    apps.get_model("pricing", "CommissionRule").objects.filter(scope_type="GLOBAL").delete()


class Migration(migrations.Migration):
    dependencies = [("pricing", "0001_initial")]
    operations = [migrations.RunPython(seed, unseed)]
