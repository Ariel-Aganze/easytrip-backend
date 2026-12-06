from __future__ import annotations

from datetime import date as date_cls

from django.utils.translation import gettext as _
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.generics import ListAPIView, RetrieveAPIView, get_object_or_404
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.viewsets import ModelViewSet

from apps.operators.selectors import get_operator_for_user

from .. import services
from ..models import Trip
from ..selectors import published_trips, search_trips, trips_for_user
from .serializers import (
    TripDetailSerializer,
    TripManagementSerializer,
    TripSearchResultSerializer,
)


# --- Operator management ----------------------------------------------------
class TripManagementViewSet(ModelViewSet):
    queryset = Trip.objects.none()  # schema hint; get_queryset() scopes per user
    serializer_class = TripManagementSerializer

    def _operator(self):
        operator = get_operator_for_user(self.request.user)
        if operator is None:
            raise NotFound(_("You do not have an operator profile."))
        return operator

    def get_queryset(self):
        return trips_for_user(self.request.user)

    def perform_create(self, serializer):
        serializer.instance = services.create_trip(
            operator=self._operator(), **serializer.validated_data
        )

    def perform_update(self, serializer):
        serializer.instance = services.update_trip(
            trip=serializer.instance, **serializer.validated_data
        )

    @action(detail=True, methods=["post"])
    def publish(self, request, pk=None):
        trip = services.publish_trip(trip=self.get_object())
        return Response(self.get_serializer(trip).data)

    @action(detail=True, methods=["post"])
    def unpublish(self, request, pk=None):
        trip = services.unpublish_trip(trip=self.get_object())
        return Response(self.get_serializer(trip).data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        trip = services.cancel_trip(trip=self.get_object(), actor=request.user)
        return Response(self.get_serializer(trip).data)

    @action(detail=True, methods=["post"], url_path="assign-driver")
    def assign_driver(self, request, pk=None):
        """POST {"driver": "<uuid>" | null} — works on published trips too."""
        from apps.fleet.models import Driver

        driver_id = request.data.get("driver")
        driver = (
            get_object_or_404(Driver, pk=driver_id, operator=self._operator())
            if driver_id
            else None
        )
        trip = services.assign_driver(trip=self.get_object(), driver=driver)
        return Response(self.get_serializer(trip).data)

    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        trip = services.complete_trip(trip=self.get_object())
        return Response(self.get_serializer(trip).data)


# --- Public -----------------------------------------------------------------
@extend_schema(
    parameters=[
        OpenApiParameter("origin", str, required=True, description="Origin city UUID"),
        OpenApiParameter("destination", str, required=True, description="Destination city UUID"),
        OpenApiParameter("date", str, required=True, description="Departure date, YYYY-MM-DD"),
        OpenApiParameter("passengers", int, description="Seats needed (default 1)"),
        OpenApiParameter("ordering", str, description="price | -price | departure | -departure"),
    ]
)
class TripSearchView(ListAPIView):
    permission_classes = [AllowAny]
    serializer_class = TripSearchResultSerializer

    def get_queryset(self):
        params = self.request.query_params
        origin = params.get("origin")
        destination = params.get("destination")
        date_str = params.get("date")
        if not (origin and destination and date_str):
            raise ValidationError(_("origin, destination and date are required."))
        try:
            day = date_cls.fromisoformat(date_str)
        except ValueError:
            # Fixed: appended 'from None' 👇
            raise ValidationError(_("date must be in YYYY-MM-DD format.")) from None
        try:
            passengers = int(params.get("passengers", "1"))
        except ValueError:
            # Fixed: appended 'from None' 👇
            raise ValidationError(_("passengers must be an integer.")) from None
        if passengers < 1:
            raise ValidationError(_("passengers must be at least 1."))
        return search_trips(
            origin_id=origin,
            destination_id=destination,
            day=day,
            passengers=passengers,
            ordering=params.get("ordering"),
        )


class TripDetailView(RetrieveAPIView):
    permission_classes = [AllowAny]
    serializer_class = TripDetailSerializer

    def get_queryset(self):
        return published_trips().select_related(
            "route__origin__country", "route__destination__country"
        )

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx["display_currency"] = _display_currency(self.request)
        return ctx


def _display_currency(request) -> str | None:
    from apps.geo.models import Currency

    code = (request.query_params.get("display_currency") or "").upper() or None
    if code and not Currency.objects.filter(code=code, is_active=True).exists():
        raise ValidationError(
            {"display_currency": _("Unknown currency %(code)s.") % {"code": repr(code)}}
        )
    return code
