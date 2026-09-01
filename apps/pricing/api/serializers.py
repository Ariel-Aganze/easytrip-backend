from __future__ import annotations

from rest_framework import serializers

from apps.fleet.models import VehicleType
from apps.geo.models import Country
from apps.operators.models import Operator
from apps.routing.models import Route

from ..models import CommissionRule


class CommissionRuleSerializer(serializers.ModelSerializer):
    country = serializers.SlugRelatedField(
        slug_field="code", queryset=Country.objects.all(), required=False, allow_null=True
    )
    vehicle_type = serializers.SlugRelatedField(
        slug_field="code", queryset=VehicleType.objects.all(), required=False, allow_null=True
    )
    operator = serializers.PrimaryKeyRelatedField(
        queryset=Operator.objects.all(), required=False, allow_null=True
    )
    route = serializers.PrimaryKeyRelatedField(
        queryset=Route.objects.all(), required=False, allow_null=True
    )

    class Meta:
        model = CommissionRule
        fields = [
            "id",
            "scope_type",
            "country",
            "vehicle_type",
            "operator",
            "route",
            "percentage",
            "is_active",
            "description",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]
