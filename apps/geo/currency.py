"""Currency conversion for display (SRS §32: distinguer prix affiché et
montant effectivement payé)."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from django.utils import timezone

from .models import Currency, ExchangeRate


def latest_rate(base: str, quote: str) -> Decimal | None:
    """Rate to turn 1 `base` into `quote`, from a direct or inverse quote."""
    if base == quote:
        return Decimal(1)
    now = timezone.now()
    direct = (
        ExchangeRate.objects.filter(base_id=base, quote_id=quote, effective_at__lte=now)
        .order_by("-effective_at")
        .first()
    )
    inverse = (
        ExchangeRate.objects.filter(base_id=quote, quote_id=base, effective_at__lte=now)
        .order_by("-effective_at")
        .first()
    )
    if direct and (not inverse or direct.effective_at >= inverse.effective_at):
        return direct.rate
    if inverse:
        return Decimal(1) / inverse.rate
    return None


def convert(amount: Decimal, base: str, quote: str) -> tuple[Decimal, Decimal] | None:
    """(converted amount rounded to the quote currency's minor units, rate),
    or None when no rate is known."""
    rate = latest_rate(base, quote)
    if rate is None:
        return None
    places = Currency.objects.filter(code=quote).values_list("decimal_places", flat=True).first()
    exp = Decimal(1).scaleb(-(places if places is not None else 2))
    return (amount * rate).quantize(exp, rounding=ROUND_HALF_UP), rate.quantize(Decimal("1e-8"))
