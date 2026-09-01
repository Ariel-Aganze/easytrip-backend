from __future__ import annotations

from django.db.models import QuerySet

from .models import City, Country, Currency


def active_currencies() -> QuerySet[Currency]:
    return Currency.objects.filter(is_active=True)


def active_countries() -> QuerySet[Country]:
    return Country.objects.filter(is_active=True).select_related("default_currency")


def active_cities(*, country_code: str | None = None) -> QuerySet[City]:
    qs = City.objects.filter(is_active=True, country__is_active=True).select_related("country")
    if country_code:
        qs = qs.filter(country__code=country_code.upper())
    return qs
