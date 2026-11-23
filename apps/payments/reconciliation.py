"""Internal financial reconciliation (SRS §15, §22 Finances: réconciliation).

For each currency it derives the platform's revenue two independent ways and
reports any difference:

  by cash flow:   collected - refunded - paid_out          (money we hold)
                  - refunds_owed - payouts_owed            (money we owe out)
                  + operator_debt                          (money owed to us)
  by bookings:    commission kept on each paid booking
                  (full commission if confirmed; commission minus the
                  refunded share if cancelled with a policy refund)

They must match. A non-zero difference, or any listed anomaly, needs a human.
Comparison with the provider's own statements needs Onafriq's settlement API
and is not covered here.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db.models import Sum
from django.utils import timezone

from apps.bookings.models import Booking
from apps.refunds.models import Refund

from .models import OperatorLedgerEntry, Payment, Payout
from .services import operator_entitlement

ZERO = Decimal("0.00")
_UNSENT = (Payout.Status.PENDING, Payout.Status.FAILED)


def _sum(qs, field, by="currency_id") -> dict[str, Decimal]:
    rows = qs.values(by).annotate(total=Sum(field)).order_by()
    return {r[by]: r["total"] or ZERO for r in rows}


def _recovery(payout) -> Decimal:
    return sum((e.amount for e in payout.ledger_entries.all() if e.kind == "RECOVERY"), ZERO)


def reconciliation_report() -> dict:
    collected = _sum(Payment.objects.filter(status=Payment.Status.SUCCESS), "amount")
    refunded = _sum(Refund.objects.filter(status=Refund.Status.SUCCESS), "refund_amount")
    refunds_owed = _sum(Refund.objects.exclude(status=Refund.Status.SUCCESS), "refund_amount")
    paid_out = _sum(Payout.objects.filter(status=Payout.Status.SUCCESS), "amount")
    ledger = _sum(OperatorLedgerEntry.objects.all(), "amount")

    payouts_owed: dict[str, Decimal] = defaultdict(lambda: ZERO)
    for payout in Payout.objects.filter(status=Payout.Status.PROCESSING):
        payouts_owed[payout.currency_id] += payout.amount  # in flight, amount fixed
    for payout in (
        Payout.objects.filter(status__in=_UNSENT)
        .select_related("booking")
        .prefetch_related("ledger_entries", "booking__payments", "booking__refunds")
    ):
        owed = operator_entitlement(payout.booking) - _recovery(payout)
        payouts_owed[payout.currency_id] += max(owed, ZERO)

    missing_payout = list(
        Booking.objects.filter(
            status=Booking.Status.CONFIRMED,
            payout__isnull=True,
            payments__status=Payment.Status.SUCCESS,
        ).distinct()
    )
    for booking in missing_payout:
        payouts_owed[booking.currency_id] += operator_entitlement(booking)

    commission: dict[str, Decimal] = defaultdict(lambda: ZERO)
    paid_bookings = (
        Booking.objects.filter(payments__status=Payment.Status.SUCCESS)
        .distinct()
        .prefetch_related("refunds")
    )
    for booking in paid_bookings:
        if booking.status == Booking.Status.CONFIRMED:
            commission[booking.currency_id] += booking.commission_amount
        elif booking.status == Booking.Status.CANCELLED:
            cancellation = next(
                (r for r in booking.refunds.all() if r.kind == Refund.Kind.CANCELLATION), None
            )
            if cancellation is not None:
                commission[booking.currency_id] += (
                    booking.commission_amount - cancellation.platform_adjustment
                )

    currencies = sorted(
        {*collected, *refunded, *refunds_owed, *paid_out, *ledger, *payouts_owed, *commission}
    )
    totals = []
    for code in currencies:
        debt = max(-ledger.get(code, ZERO), ZERO)
        held = collected.get(code, ZERO) - refunded.get(code, ZERO) - paid_out.get(code, ZERO)
        by_cash = held - refunds_owed.get(code, ZERO) - payouts_owed[code] + debt
        by_bookings = commission[code]
        totals.append(
            {
                "currency": code,
                "collected": str(collected.get(code, ZERO)),
                "refunded": str(refunded.get(code, ZERO)),
                "paid_out": str(paid_out.get(code, ZERO)),
                "held": str(held),
                "refunds_owed": str(refunds_owed.get(code, ZERO)),
                "payouts_owed": str(payouts_owed[code]),
                "operator_debt": str(debt),
                "revenue_by_cash_flow": str(by_cash),
                "revenue_by_bookings": str(by_bookings),
                "difference": str(by_cash - by_bookings),
                "balanced": by_cash == by_bookings,
            }
        )

    stale = timezone.now() - timedelta(hours=24)
    anomalies = {
        "confirmed_without_payout": [b.reference for b in missing_payout],
        "payouts_failed_permanently": list(
            Payout.objects.filter(
                status=Payout.Status.FAILED, attempts__gte=settings.PAYOUT_MAX_ATTEMPTS
            ).values_list("reference", flat=True)
        ),
        "payouts_processing_over_24h": list(
            Payout.objects.filter(
                status=Payout.Status.PROCESSING, updated_at__lt=stale
            ).values_list("reference", flat=True)
        ),
        "refunds_failed": list(
            Refund.objects.filter(status=Refund.Status.FAILED).values_list("reference", flat=True)
        ),
        "paid_without_seat_or_refund": [
            p.reference
            for p in Payment.objects.filter(status=Payment.Status.SUCCESS)
            .exclude(booking__status=Booking.Status.CONFIRMED)
            .exclude(refunds__isnull=False)
            .exclude(booking__refunds__kind=Refund.Kind.CANCELLATION)
            .distinct()
        ],
    }
    return {
        "generated_at": timezone.now().isoformat(),
        "balanced": all(t["balanced"] for t in totals) and not any(anomalies.values()),
        "totals": totals,
        "anomalies": anomalies,
    }
