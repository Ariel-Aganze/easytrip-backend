"""Admin finance (SRS §22 Finances: paiements, commissions, remboursements,
payouts, réconciliation)."""

from __future__ import annotations

from django.db.models import Q
from django.utils.translation import gettext as _
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.generics import ListAPIView, get_object_or_404
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import audit
from apps.common.exceptions import ApplicationError
from apps.common.permissions import IsAdministrator

from .. import services
from ..models import OperatorLedgerEntry, Payment, Payout
from ..reconciliation import reconciliation_report
from .operator_serializers import OperatorPayoutSerializer


def _choice(params, key, choices):
    value = params.get(key)
    if value and value not in choices:
        raise ValidationError({key: _("Must be one of %(value1)s.") % {"value1": list(choices)}})
    return value


class AdminPaymentSerializer(serializers.ModelSerializer):
    booking_reference = serializers.CharField(source="booking.reference")
    booking_status = serializers.CharField(source="booking.status")
    customer_phone = serializers.CharField(source="booking.customer.phone_number")
    currency = serializers.CharField(source="currency.code")

    class Meta:
        model = Payment
        fields = [
            "id",
            "reference",
            "booking",
            "booking_reference",
            "booking_status",
            "customer_phone",
            "provider",
            "provider_reference",
            "network",
            "msisdn",
            "amount",
            "currency",
            "status",
            "failure_reason",
            "created_at",
            "processed_at",
        ]
        read_only_fields = fields


class AdminPaymentListView(ListAPIView):
    """GET /admin/payments/?status=&network=&q= (q: payment/booking ref, provider ref, msisdn)"""

    permission_classes = [IsAdministrator]
    serializer_class = AdminPaymentSerializer

    def get_queryset(self):
        qs = Payment.objects.select_related("booking__customer", "currency").order_by("-created_at")
        params = self.request.query_params
        if status := _choice(params, "status", Payment.Status.values):
            qs = qs.filter(status=status)
        if network := params.get("network"):
            qs = qs.filter(network=network)
        if q := params.get("q", "").strip():
            qs = qs.filter(
                Q(reference__icontains=q)
                | Q(booking__reference__icontains=q)
                | Q(provider_reference__icontains=q)
                | Q(msisdn__icontains=q)
            )
        return qs


class AdminPayoutSerializer(OperatorPayoutSerializer):
    operator = serializers.UUIDField(source="operator_id")
    operator_name = serializers.CharField(source="operator.display_name")
    provider_reference = serializers.CharField()

    class Meta(OperatorPayoutSerializer.Meta):
        fields = OperatorPayoutSerializer.Meta.fields + [
            "operator",
            "operator_name",
            "provider_reference",
        ]
        read_only_fields = fields


def _payouts():
    return Payout.objects.select_related("booking", "currency", "payout_account", "operator")


class AdminPayoutListView(ListAPIView):
    """GET /admin/payouts/?status=&operator="""

    permission_classes = [IsAdministrator]
    serializer_class = AdminPayoutSerializer

    def get_queryset(self):
        qs = _payouts().order_by("-created_at")
        params = self.request.query_params
        if status := _choice(params, "status", Payout.Status.values):
            qs = qs.filter(status=status)
        if operator := params.get("operator"):
            qs = qs.filter(operator_id=operator)
        return qs


class AdminPayoutRetryView(APIView):
    """POST /admin/payouts/{id}/retry/ — re-send a FAILED payout now (also past
    PAYOUT_MAX_ATTEMPTS, e.g. after the operator fixed their payout account)."""

    serializer_class = AdminPayoutSerializer
    permission_classes = [IsAdministrator]

    def post(self, request, pk):
        payout = get_object_or_404(Payout, pk=pk)
        if payout.status != Payout.Status.FAILED:
            raise ApplicationError(_("Only a failed payout can be retried."))
        payout = services.initiate_payout(booking=payout.booking)
        audit(
            action="payout.retry",
            target=payout,
            request=request,
            status=payout.status,
            amount=payout.amount,
            currency=payout.currency_id,
        )
        return Response(AdminPayoutSerializer(_payouts().get(pk=payout.pk)).data)


class AdminLedgerSerializer(serializers.ModelSerializer):
    operator_name = serializers.CharField(source="operator.display_name")
    booking_reference = serializers.CharField(source="booking.reference", default=None)
    payout_reference = serializers.CharField(source="payout.reference", default=None)
    refund_reference = serializers.CharField(source="refund.reference", default=None)

    class Meta:
        model = OperatorLedgerEntry
        fields = [
            "id",
            "created_at",
            "operator",
            "operator_name",
            "kind",
            "amount",
            "currency",
            "booking_reference",
            "payout_reference",
            "refund_reference",
            "note",
        ]
        read_only_fields = fields


class AdminLedgerListView(ListAPIView):
    """GET /admin/ledger/?operator=&kind= — clawbacks and recoveries."""

    permission_classes = [IsAdministrator]
    serializer_class = AdminLedgerSerializer

    def get_queryset(self):
        qs = OperatorLedgerEntry.objects.select_related("operator", "booking", "payout", "refund")
        params = self.request.query_params
        if operator := params.get("operator"):
            qs = qs.filter(operator_id=operator)
        if kind := _choice(params, "kind", OperatorLedgerEntry.Kind.values):
            qs = qs.filter(kind=kind)
        return qs


class AdminReconciliationView(APIView):
    """GET /admin/reconciliation/ — per-currency balance check + anomalies."""

    permission_classes = [IsAdministrator]

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request):
        return Response(reconciliation_report())
