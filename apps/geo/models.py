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
    # SRS §31: per-country settings.
    payment_networks = models.JSONField(
        default=list,
        blank=True,
        help_text=_('Mobile Money networks offered here, e.g. ["MPESA", "AIRTEL_MONEY"].'),
    )
    vat_rate = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=0,
        help_text=_("VAT % on the platform commission (informational until tax rules are set)."),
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
    # IANA zone. Trip times are stored in UTC and shown in the departure city's
    # local time (DRC alone spans two zones: Kinshasa UTC+1, Goma UTC+2).
    timezone = models.CharField(max_length=64, default="Africa/Lubumbashi")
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


class ExchangeRate(BaseModel):
    """1 `base` = `rate` × `quote`, from `effective_at` (SRS §32). Used only to
    *display* approximate prices in another currency; customers always pay in
    the trip's currency."""

    base = models.ForeignKey(Currency, on_delete=models.PROTECT, related_name="rates_as_base")
    quote = models.ForeignKey(Currency, on_delete=models.PROTECT, related_name="rates_as_quote")
    rate = models.DecimalField(max_digits=18, decimal_places=8)
    effective_at = models.DateTimeField()
    source = models.CharField(max_length=64, blank=True, default="manual")

    class Meta:
        ordering = ["-effective_at"]
        indexes = [models.Index(fields=["base", "quote", "effective_at"])]
        constraints = [
            models.CheckConstraint(condition=models.Q(rate__gt=0), name="ck_rate_positive"),
            models.CheckConstraint(
                condition=~models.Q(base=models.F("quote")), name="ck_rate_distinct_currencies"
            ),
        ]

    def __str__(self) -> str:
        return f"1 {self.base_id} = {self.rate} {self.quote_id} @ {self.effective_at:%Y-%m-%d}"
