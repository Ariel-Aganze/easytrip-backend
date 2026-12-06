from __future__ import annotations

from django.utils.translation import gettext as _
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.viewsets import ModelViewSet, ReadOnlyModelViewSet

from apps.common.exceptions import ApplicationError
from apps.common.permissions import IsOperator
from apps.operators.selectors import get_operator_for_user

from .. import services
from ..models import Driver, Vehicle, VehicleType
from ..selectors import vehicles_for_user
from .serializers import (
    DriverSerializer,
    SeatLayoutSerializer,
    SeatSerializer,
    VehicleSerializer,
    VehicleTypeSerializer,
)


class VehicleTypeViewSet(ReadOnlyModelViewSet):
    lookup_field = "code"  # natural key (primary key is the code)
    permission_classes = [AllowAny]
    serializer_class = VehicleTypeSerializer
    pagination_class = None

    def get_queryset(self):
        return VehicleType.objects.filter(is_active=True)


class VehicleViewSet(ModelViewSet):
    queryset = Vehicle.objects.none()  # schema hint; get_queryset() scopes per user
    serializer_class = VehicleSerializer

    def _operator(self):
        operator = get_operator_for_user(self.request.user)
        if operator is None:
            raise NotFound(_("You do not have an operator profile."))
        return operator

    def get_queryset(self):
        return vehicles_for_user(self.request.user)

    def perform_create(self, serializer):
        serializer.instance = services.create_vehicle(
            operator=self._operator(), **serializer.validated_data
        )

    def perform_update(self, serializer):
        serializer.instance = services.update_vehicle(
            vehicle=serializer.instance, **serializer.validated_data
        )

    @action(detail=True, methods=["get", "post"], url_path="seats")
    def seats(self, request, pk=None):
        vehicle = self.get_object()  # scoped to the operator by get_queryset
        if request.method == "POST":
            serializer = SeatLayoutSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            services.configure_seats(vehicle=vehicle, layout=serializer.validated_data["layout"])
            vehicle.refresh_from_db()
        return Response(SeatSerializer(vehicle.seats.all(), many=True).data)


class DriverViewSet(ModelViewSet):
    """CRUD /fleet/drivers/ for the operator's own drivers (?status=ACTIVE)."""

    queryset = Driver.objects.none()  # schema hint; get_queryset() scopes per user

    permission_classes = [IsOperator]
    serializer_class = DriverSerializer

    def _operator(self):
        operator = get_operator_for_user(self.request.user)
        if operator is None:
            raise NotFound(_("You do not have an operator profile."))
        return operator

    def get_queryset(self):
        qs = Driver.objects.filter(operator=self._operator())
        if status := self.request.query_params.get("status"):
            qs = qs.filter(status=status)
        return qs

    def perform_create(self, serializer):
        operator = self._operator()
        license_number = serializer.validated_data["license_number"]
        if Driver.objects.filter(operator=operator, license_number=license_number).exists():
            raise ApplicationError(_("A driver with this licence number already exists."))
        serializer.save(operator=operator)

    def perform_destroy(self, instance):
        if instance.trips.filter(status__in=["DRAFT", "PUBLISHED"]).exists():
            raise ApplicationError(
                _(
                    "This driver is assigned to upcoming trips. Reassign them or mark the driver inactive instead."
                )
            )
        instance.delete()
