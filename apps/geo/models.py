from __future__ import annotations

from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel, TimeStampedModel


class Currency(TimeStampedModel):
    """ISO 4217 currency. Natural key = the 3-letter code."""

    code = models.CharField(_("ISO 4217 code"), primary_key=True, max_length=3)
    name = models.CharField(max_length=64)
    symbol = models.CharField(max_length=8, blank=True)
    decimal_places = models.PositiveSmallIntegerField(
        default=2, help_text=_("Minor units; 0 for RWF/UGX, 2 for USD/KES/CDF.")
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name = _("currency")
        verbose_name_plural = _("currencies")
        ordering = ["code"]

    def __str__(self) -> str:
        return self.code


class Country(TimeStampedModel):
    """ISO 3166-1 alpha-2 country + its per-country defaults."""

    class Language(models.TextChoices):
        EN = "en", _("English")
        FR = "fr", _("Français")

    code = models.CharField(_("ISO 3166-1 alpha-2"), primary_key=True, max_length=2)
    name = models.CharField(max_length=128)
    calling_code = models.CharField(_("phone calling code"), max_length=6)  # e.g. +243
    default_currency = models.ForeignKey(
        Currency, on_delete=models.PROTECT, related_name="countries"
    )
    default_language = models.CharField(max_length=5, choices=Language.choices, default=Language.FR)
    is_active = models.BooleanField(
        default=False, help_text=_("Only active countries are open for booking.")
    )

    class Meta:
        verbose_name = _("country")
        verbose_name_plural = _("countries")
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.code})"


class City(BaseModel):
    """A place that can be a trip origin or destination (Goma, Kigali, …)."""

    country = models.ForeignKey(Country, on_delete=models.PROTECT, related_name="cities")
    name = models.CharField(max_length=128)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name = _("city")
        verbose_name_plural = _("cities")
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["country", "name"], name="uq_city_country_name"),
        ]

    def __str__(self) -> str:
        return f"{self.name}, {self.country_id}"
