from django.db import migrations

# SRS §12: Mobile Money networks per launch country.
NETWORKS = {
    "CD": ["MPESA", "AIRTEL_MONEY", "ORANGE_MONEY"],
    "RW": ["MTN_MOMO", "AIRTEL_MONEY"],
    "KE": ["MPESA", "AIRTEL_MONEY"],
    "UG": ["MTN_MOMO", "AIRTEL_MONEY"],
}


def seed(apps, schema_editor):
    Country = apps.get_model("geo", "Country")
    for code, networks in NETWORKS.items():
        Country.objects.filter(code=code).update(payment_networks=networks)


class Migration(migrations.Migration):
    dependencies = [("geo", "0003_country_payment_networks_country_vat_rate_and_more")]

    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
