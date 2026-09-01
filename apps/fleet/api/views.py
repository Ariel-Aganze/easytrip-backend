from __future__ import annotations

from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.viewsets import ModelViewSet, ReadOnlyModelViewSet

from apps.operators.selectors import get_operator_for_user

from .. import services
from ..models import VehicleType
from ..selectors import vehicles_for_user
from .serializers import (
    SeatLayoutSerializer,
    SeatSerializer,
    VehicleSerializer,
    VehicleTypeSerializer,
)


class VehicleTypeViewSet(ReadOnlyModelViewSet):
    permission_classes = [AllowAny]
    serializer_class = VehicleTypeSerializer
    pagination_class = None

    def get_queryset(self):
        return VehicleType.objects.filter(is_active=True)


class VehicleViewSet(ModelViewSet):
    serializer_class = VehicleSerializer

    def _operator(self):
        operator = get_operator_for_user(self.request.user)
        if operator is None:
            raise NotFound("You do not have an operator profile.")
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
