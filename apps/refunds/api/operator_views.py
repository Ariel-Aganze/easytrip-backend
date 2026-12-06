"""Operator cancellation policy (SRS §20: "Les règles pourront être configurables")."""

from __future__ import annotations

from decimal import Decimal

from django.db import transaction
from django.utils.translation import gettext as _
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import audit
from apps.common.permissions import IsOperator
from apps.operators.selectors import require_operator

from ..models import CancellationPolicy, CancellationTier
from ..services import resolve_policy


class TierSerializer(serializers.Serializer):
    min_hours_before = serializers.IntegerField(min_value=0, max_value=24 * 90)
    refund_percentage = serializers.DecimalField(
        max_digits=5, decimal_places=2, min_value=Decimal(0), max_value=Decimal(100)
    )


class PolicyInputSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=128)
    tiers = TierSerializer(many=True)

    def validate_tiers(self, tiers):
        if not tiers:
            raise serializers.ValidationError(_("At least one tier is required."))
        hours = [t["min_hours_before"] for t in tiers]
        if len(hours) != len(set(hours)):
            raise serializers.ValidationError(_("Each tier needs a different min_hours_before."))
        ordered = sorted(tiers, key=lambda t: -t["min_hours_before"])
        for earlier, later in zip(ordered, ordered[1:], strict=False):
            if later["refund_percentage"] > earlier["refund_percentage"]:
                raise serializers.ValidationError(
                    _("Cancelling later can't refund more than cancelling earlier.")
                )
        return ordered


def _policy_payload(policy, operator) -> dict:
    if policy is None:
        return {"is_default": True, "name": None, "tiers": []}
    return {
        "id": str(policy.id),
        "is_default": policy.operator_id != operator.id,
        "name": policy.name,
        "tiers": [
            {"min_hours_before": t.min_hours_before, "refund_percentage": str(t.refund_percentage)}
            for t in policy.tiers.all()
        ],
    }


class OperatorCancellationPolicyView(APIView):
    """GET/PUT/DELETE /operator/cancellation-policy/

    GET shows the policy in force (the platform default unless the operator
    set their own). PUT replaces the operator's own policy; DELETE reverts to
    the platform default. Changes apply to future cancellations only."""

    permission_classes = [IsOperator]

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request):
        operator = require_operator(request.user)
        return Response(_policy_payload(resolve_policy(operator), operator))

    @extend_schema(request=PolicyInputSerializer, responses=OpenApiTypes.OBJECT)
    @transaction.atomic
    def put(self, request):
        operator = require_operator(request.user)
        serializer = PolicyInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        before = _policy_payload(resolve_policy(operator), operator)

        CancellationPolicy.objects.filter(operator=operator, is_active=True).update(is_active=False)
        policy = CancellationPolicy.objects.create(operator=operator, name=data["name"])
        CancellationTier.objects.bulk_create(
            [CancellationTier(policy=policy, **tier) for tier in data["tiers"]]
        )
        payload = _policy_payload(
            CancellationPolicy.objects.prefetch_related("tiers").get(pk=policy.pk), operator
        )
        audit(
            action="cancellation_policy.update",
            target=operator,
            request=request,
            before=before,
            after=payload,
        )
        return Response(payload)

    @extend_schema(responses={204: None})
    def delete(self, request):
        operator = require_operator(request.user)
        updated = CancellationPolicy.objects.filter(operator=operator, is_active=True).update(
            is_active=False
        )
        if updated:
            audit(action="cancellation_policy.reset", target=operator, request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)
