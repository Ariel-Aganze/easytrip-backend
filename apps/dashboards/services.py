from __future__ import annotations

from django.db.models import QuerySet, Sum
from django.utils import timezone

from apps.bookings.models import Booking
from apps.operators.models import Operator
from apps.payments.models import OperatorLedgerEntry, Payment, Payout
from apps.refunds.models import Refund
from apps.trips.models import Trip


def _sum_by_currency(qs: QuerySet, field: str) -> dict[str, str]:
    rows = qs.values("currency__code").annotate(total=Sum(field)).order_by()
    return {r["currency__code"]: str(r["total"] or 0) for r in rows}


def _count(qs: QuerySet) -> int:
    return qs.count()


def _payout_summary(qs: QuerySet) -> dict:
    processing = qs.filter(status__in=[Payout.Status.PENDING, Payout.Status.PROCESSING])
    return {
        "success": {
            "count": _count(qs.filter(status=Payout.Status.SUCCESS)),
            "by_currency": _sum_by_currency(qs.filter(status=Payout.Status.SUCCESS), "amount"),
        },
        "pending": {
            "count": _count(processing),
            "by_currency": _sum_by_currency(processing, "amount"),
        },
        "failed": {
            "count": _count(qs.filter(status=Payout.Status.FAILED)),
            "by_currency": _sum_by_currency(qs.filter(status=Payout.Status.FAILED), "amount"),
        },
    }


def operator_dashboard(operator: Operator) -> dict:
    now = timezone.now()
    today = now.date()
    confirmed = Booking.objects.filter(trip__operator=operator, status=Booking.Status.CONFIRMED)
    today_confirmed = confirmed.filter(confirmed_at__date=today)
    upcoming = Trip.objects.filter(
        operator=operator, status=Trip.Status.PUBLISHED, departure_datetime__gte=now
    )

    return {
        "today": {
            "bookings": today_confirmed.count(),
            "seats_sold": today_confirmed.aggregate(n=Sum("quantity"))["n"] or 0,
            "revenue_net_by_currency": _sum_by_currency(today_confirmed, "operator_amount"),
        },
        "upcoming_trips": upcoming.count(),
        "totals": {
            "confirmed_bookings": confirmed.count(),
            "gross_by_currency": _sum_by_currency(confirmed, "ticket_total"),
            "net_by_currency": _sum_by_currency(confirmed, "operator_amount"),
            "commission_by_currency": _sum_by_currency(confirmed, "commission_amount"),
            "cancellations": Booking.objects.filter(
                trip__operator=operator, status=Booking.Status.CANCELLED
            ).count(),
        },
        "seats_upcoming": {
            "sold": upcoming.aggregate(n=Sum("seats_booked"))["n"] or 0,
            "capacity": upcoming.aggregate(n=Sum("total_seats"))["n"] or 0,
        },
        "payouts": _payout_summary(Payout.objects.filter(operator=operator)),
        # Clawbacks from refunds issued after payout, still to be withheld.
        "balance_owed_by_currency": _debt_by_currency(operator),
    }


def _debt_by_currency(operator: Operator) -> dict[str, str]:
    rows = (
        OperatorLedgerEntry.objects.filter(operator=operator)
        .values("currency__code")
        .annotate(total=Sum("amount"))
        .order_by()
    )
    return {r["currency__code"]: str(-r["total"]) for r in rows if r["total"] < 0}


def admin_dashboard() -> dict:
    now = timezone.now()
    today = now.date()
    confirmed = Booking.objects.filter(status=Booking.Status.CONFIRMED)

    return {
        "operators": {
            "total": Operator.objects.count(),
            "pending": Operator.objects.filter(status=Operator.Status.PENDING).count(),
            "approved": Operator.objects.filter(status=Operator.Status.APPROVED).count(),
            "suspended": Operator.objects.filter(status=Operator.Status.SUSPENDED).count(),
        },
        "trips": {
            "published_upcoming": Trip.objects.filter(
                status=Trip.Status.PUBLISHED, departure_datetime__gte=now
            ).count(),
        },
        "bookings": {
            "confirmed": confirmed.count(),
            "today": confirmed.filter(confirmed_at__date=today).count(),
        },
        "finance": {
            "gross_volume_by_currency": _sum_by_currency(confirmed, "ticket_total"),
            "platform_commission_by_currency": _sum_by_currency(confirmed, "commission_amount"),
            "operator_net_by_currency": _sum_by_currency(confirmed, "operator_amount"),
            "refunds_by_currency": _sum_by_currency(
                Refund.objects.filter(status=Refund.Status.SUCCESS), "refund_amount"
            ),
        },
        "payments": {
            "success": Payment.objects.filter(status=Payment.Status.SUCCESS).count(),
            "failed": Payment.objects.filter(status=Payment.Status.FAILED).count(),
        },
        "payouts": _payout_summary(Payout.objects.all()),
    }
