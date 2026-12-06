from __future__ import annotations

from collections import defaultdict
from decimal import Decimal

from django.db.models import Sum
from django.utils.translation import gettext as _
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework.exceptions import ValidationError
from rest_framework.generics import ListAPIView
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.bookings.models import Booking
from apps.common.permissions import IsOperator
from apps.operators.selectors import require_operator

from ..models import OperatorLedgerEntry, Payout
from .operator_serializers import OperatorPayoutSerializer

ZERO = Decimal("0.00")
_UNSENT = [Payout.Status.PENDING, Payout.Status.PROCESSING, Payout.Status.FAILED]


class OperatorPayoutListView(ListAPIView):
    """GET /operator/payouts/?status= — the operator's payout history."""

    permission_classes = [IsOperator]
    serializer_class = OperatorPayoutSerializer

    def get_queryset(self):
        qs = (
            Payout.objects.filter(operator=require_operator(self.request.user))
            .select_related("booking", "currency", "payout_account")
            .order_by("-created_at")
        )
        if status := self.request.query_params.get("status"):
            if status not in Payout.Status.values:
                raise ValidationError(
                    {"status": _("Must be one of %(values)s.") % {"values": Payout.Status.values}}
                )
            qs = qs.filter(status=status)
        return qs


def _by_currency(qs, field: str, currency_field: str = "currency__code") -> dict[str, Decimal]:
    rows = qs.values(currency_field).annotate(total=Sum(field)).order_by()
    return {r[currency_field]: r["total"] or ZERO for r in rows}


def operator_earnings(operator) -> list[dict]:
    """Per-currency roll-up:
    gross/commission/net  - confirmed (paid, not cancelled) bookings;
    paid_out              - money actually sent to the operator;
    pending               - entitlement on payouts not yet sent (pending/in flight/failed);
    balance_owed          - clawbacks still to be withheld from future payouts.
    """
    confirmed = Booking.objects.filter(trip__operator=operator, status=Booking.Status.CONFIRMED)
    payouts = Payout.objects.filter(operator=operator)
    gross = _by_currency(confirmed, "ticket_total")
    commission = _by_currency(confirmed, "commission_amount")
    net = _by_currency(confirmed, "operator_amount")
    paid_out = _by_currency(payouts.filter(status=Payout.Status.SUCCESS), "amount")
    pending = _by_currency(payouts.filter(status__in=_UNSENT), "gross_amount")
    ledger = _by_currency(OperatorLedgerEntry.objects.filter(operator=operator), "amount")

    rows: dict[str, dict] = defaultdict(dict)
    for code in {*gross, *paid_out, *pending, *ledger}:
        rows[code] = {
            "currency": code,
            "gross": str(gross.get(code, ZERO)),
            "commission": str(commission.get(code, ZERO)),
            "net": str(net.get(code, ZERO)),
            "paid_out": str(paid_out.get(code, ZERO)),
            "pending": str(pending.get(code, ZERO)),
            "balance_owed": str(max(-ledger.get(code, ZERO), ZERO)),
        }
    return [rows[c] for c in sorted(rows)]


class OperatorEarningsView(APIView):
    """GET /operator/earnings/ — earnings per currency (a list, unpaginated)."""

    permission_classes = [IsOperator]

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request):
        return Response(operator_earnings(require_operator(request.user)))
