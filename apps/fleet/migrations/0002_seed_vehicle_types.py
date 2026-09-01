from django.db import migrations

VEHICLE_TYPES = [
    ("BUS", "Bus"),
    ("MINIBUS", "Minibus"),
    ("VAN", "Van"),
    ("TAXI", "Taxi"),
    ("PRIVATE", "Private vehicle"),
    ("SHUTTLE", "Shuttle"),
]


def seed(apps, schema_editor):
    VehicleType = apps.get_model("fleet", "VehicleType")
    for code, name in VEHICLE_TYPES:
        VehicleType.objects.update_or_create(code=code, defaults={"name": name, "is_active": True})


def unseed(apps, schema_editor):
    apps.get_model("fleet", "VehicleType").objects.all().delete()


class Migration(migrations.Migration):
    dependencies = [("fleet", "0001_initial")]
    operations = [migrations.RunPython(seed, unseed)]
