from django.db import migrations

# (code, name, symbol, decimal_places)
CURRENCIES = [
    ("USD", "US Dollar", "$", 2),
    ("CDF", "Congolese Franc", "FC", 2),
    ("RWF", "Rwandan Franc", "FRw", 0),
    ("UGX", "Ugandan Shilling", "USh", 0),
    ("KES", "Kenyan Shilling", "KSh", 2),
]

# (code, name, calling_code, currency, default_language)
COUNTRIES = [
    ("CD", "Democratic Republic of the Congo", "+243", "CDF", "fr"),
    ("RW", "Rwanda", "+250", "RWF", "en"),
    ("UG", "Uganda", "+256", "UGX", "en"),
    ("KE", "Kenya", "+254", "KES", "en"),
]

# (country_code, city_name)
CITIES = [
    ("CD", "Goma"),
    ("CD", "Bukavu"),
    ("CD", "Kinshasa"),
    ("RW", "Kigali"),
    ("UG", "Kampala"),
    ("KE", "Nairobi"),
]


def seed(apps, schema_editor):
    Currency = apps.get_model("geo", "Currency")
    Country = apps.get_model("geo", "Country")
    City = apps.get_model("geo", "City")

    for code, name, symbol, dp in CURRENCIES:
        Currency.objects.update_or_create(
            code=code,
            defaults={"name": name, "symbol": symbol, "decimal_places": dp, "is_active": True},
        )
    for code, name, calling, currency, lang in COUNTRIES:
        Country.objects.update_or_create(
            code=code,
            defaults={
                "name": name,
                "calling_code": calling,
                "default_currency_id": currency,
                "default_language": lang,
                "is_active": True,
            },
        )
    for country_code, city_name in CITIES:
        City.objects.get_or_create(
            country_id=country_code, name=city_name, defaults={"is_active": True}
        )


def unseed(apps, schema_editor):
    for model in ("City", "Country", "Currency"):
        apps.get_model("geo", model).objects.all().delete()


class Migration(migrations.Migration):
    dependencies = [("geo", "0001_initial")]
    operations = [migrations.RunPython(seed, unseed)]
