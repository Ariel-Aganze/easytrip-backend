from django.db import migrations

ZONES = {
    "Goma": "Africa/Lubumbashi",
    "Bukavu": "Africa/Lubumbashi",
    "Kinshasa": "Africa/Kinshasa",
    "Kigali": "Africa/Kigali",
    "Kampala": "Africa/Kampala",
    "Nairobi": "Africa/Nairobi",
}
COUNTRY_DEFAULT = {"RW": "Africa/Kigali", "UG": "Africa/Kampala", "KE": "Africa/Nairobi"}


def seed(apps, schema_editor):
    City = apps.get_model("geo", "City")
    for code, zone in COUNTRY_DEFAULT.items():
        City.objects.filter(country_id=code).update(timezone=zone)
    for name, zone in ZONES.items():
        City.objects.filter(name=name).update(timezone=zone)


class Migration(migrations.Migration):
    dependencies = [("geo", "0005_city_timezone")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
