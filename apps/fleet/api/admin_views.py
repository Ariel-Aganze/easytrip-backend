"""Admin vehicle verification (SRS §22 Véhicules: vérification, activation,
suspension; §23 documents du véhicule)."""

from __future__ import annotations

from django.utils.translation import gettext as _
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.generics import ListAPIView, RetrieveAPIView, get_object_or_404
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import audit
from apps.common.permissions import IsAdministrator

from .. import services
from ..models import Vehicle
from .serializers import SeatSerializer, VehicleSerializer


class AdminVehicleSerializer(VehicleSerializer):
    operator = serializers.UUIDField(source="operator_id", read_only=True)
    operator_name = serializers.CharField(source="operator.display_name", read_only=True)
    seats = SeatSerializer(many=True, read_only=True)

    class Meta(VehicleSerializer.Meta):
        fields = VehicleSerializer.Meta.fields + ["operator", "operator_name", "seats"]
        read_only_fields = fields


def _vehicles():
    return Vehicle.objects.select_related("operator", "vehicle_type").prefetch_related("seats")


class AdminVehicleListView(ListAPIView):
    """GET /admin/vehicles/?is_verified=&status=&operator=&q="""

    permission_classes = [IsAdministrator]
    serializer_class = AdminVehicleSerializer

    def get_queryset(self):
        qs = _vehicles().order_by("-created_at")
        params = self.request.query_params
        if (verified := params.get("is_verified")) in ("true", "false"):
            qs = qs.filter(is_verified=verified == "true")
        if status := params.get("status"):
            if status not in Vehicle.Status.values:
                raise ValidationError(
                    {"status": _("Must be one of %(values)s.") % {"values": Vehicle.Status.values}}
                )
            qs = qs.filter(status=status)
        if operator := params.get("operator"):
            qs = qs.filter(operator_id=operator)
        if q := params.get("q", "").strip():
            qs = qs.filter(registration_number__icontains=q)
        return qs


class AdminVehicleDetailView(RetrieveAPIView):
    permission_classes = [IsAdministrator]
    serializer_class = AdminVehicleSerializer

    def get_queryset(self):
        return _vehicles()


class _VehicleAction(APIView):
    serializer_class = AdminVehicleSerializer
    permission_classes = [IsAdministrator]
    action_name = ""

    def apply(self, vehicle):  # pragma: no cover - overridden
        raise NotImplementedError

    def post(self, request, pk):
        vehicle = self.apply(get_object_or_404(Vehicle, pk=pk))
        audit(
            action=f"vehicle.{self.action_name}",
            target=vehicle,
            request=request,
            note=request.data.get("note", ""),
        )
        return Response(AdminVehicleSerializer(vehicle).data)


class AdminVehicleVerifyView(_VehicleAction):
    action_name = "verify"

    def apply(self, vehicle):
        return services.admin_set_vehicle_verification(vehicle=vehicle, verified=True)


class AdminVehicleUnverifyView(_VehicleAction):
    action_name = "unverify"

    def apply(self, vehicle):
        return services.admin_set_vehicle_verification(vehicle=vehicle, verified=False)


class AdminVehicleSuspendView(_VehicleAction):
    action_name = "suspend"

    def apply(self, vehicle):
        return services.admin_suspend_vehicle(vehicle=vehicle)


class AdminVehicleReinstateView(_VehicleAction):
    action_name = "reinstate"

    def apply(self, vehicle):
        return services.admin_reinstate_vehicle(vehicle=vehicle)
