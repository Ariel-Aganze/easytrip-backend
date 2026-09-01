from __future__ import annotations

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.generics import get_object_or_404
from rest_framework.response import Response
from rest_framework.viewsets import ModelViewSet

from apps.common.permissions import IsAdministrator
from apps.trips.models import Trip

from .. import services
from ..models import CommissionRule
from .serializers import CommissionRuleSerializer


class CommissionRuleViewSet(ModelViewSet):
    permission_classes = [IsAdministrator]
    serializer_class = CommissionRuleSerializer

    def get_queryset(self):
        return CommissionRule.objects.select_related("country", "vehicle_type", "operator", "route")

    def perform_create(self, serializer):
        serializer.instance = services.create_commission_rule(**serializer.validated_data)

    def perform_update(self, serializer):
        serializer.instance = services.update_commission_rule(
            rule=serializer.instance, **serializer.validated_data
        )

    @extend_schema(
        parameters=[OpenApiParameter("trip", str, required=True, description="Trip UUID")]
    )
    @action(detail=False, methods=["get"])
    def preview(self, request):
        trip_id = request.query_params.get("trip")
        if not trip_id:
            raise ValidationError("trip is required.")
        trip = get_object_or_404(
            Trip.objects.select_related("operator", "route", "vehicle", "currency"), pk=trip_id
        )
        return Response(services.quote_trip(trip=trip))
