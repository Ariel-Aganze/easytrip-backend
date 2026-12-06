"""Admin trip oversight (SRS §22 Voyages: routes, horaires, prix, disponibilité)."""

from __future__ import annotations

from datetime import date

from django.utils.translation import gettext as _
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.generics import ListAPIView, RetrieveAPIView, get_object_or_404
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.permissions import IsAdministrator
from apps.geo.fields import LocalDateTimeField
from apps.geo.timezones import local_date

from .. import services
from ..models import Trip


class AdminTripSerializer(serializers.ModelSerializer):
    operator_name = serializers.CharField(source="operator.display_name")
    route_label = serializers.SerializerMethodField()
    vehicle_registration = serializers.CharField(source="vehicle.registration_number")
    driver_name = serializers.CharField(source="driver.full_name", default=None)
    currency = serializers.CharField(source="currency.code")
    seats_available = serializers.IntegerField()
    timezone = serializers.CharField(source="route.origin.timezone")
    departure_local = LocalDateTimeField(source="*")
    arrival_local = LocalDateTimeField(source="*", attr="arrival_datetime")

    class Meta:
        model = Trip
        fields = [
            "id",
            "operator",
            "operator_name",
            "route",
            "route_label",
            "vehicle",
            "vehicle_registration",
            "driver",
            "driver_name",
            "departure_datetime",
            "arrival_datetime",
            "timezone",
            "departure_local",
            "arrival_local",
            "price",
            "currency",
            "status",
            "total_seats",
            "seats_booked",
            "seats_available",
            "published_at",
            "created_at",
        ]
        read_only_fields = fields

    def get_route_label(self, obj) -> str:
        return f"{obj.route.origin.name} → {obj.route.destination.name}"


def _trips():
    return Trip.objects.select_related(
        "operator",
        "route__origin",
        "route__destination",
        "vehicle",
        "driver",
        "currency",
    )


def _date(params, key):
    raw = params.get(key)
    if not raw:
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError:
        raise ValidationError({key: _("Use YYYY-MM-DD.")}) from None


class AdminTripListView(ListAPIView):
    """GET /admin/trips/?status=&operator=&date_from=&date_to= (departure dates)."""

    permission_classes = [IsAdministrator]
    serializer_class = AdminTripSerializer

    def get_queryset(self):
        qs = _trips().order_by("-departure_datetime")
        params = self.request.query_params
        if status := params.get("status"):
            if status not in Trip.Status.values:
                raise ValidationError(
                    {"status": _("Must be one of %(values)s.") % {"values": Trip.Status.values}}
                )
            qs = qs.filter(status=status)
        if operator := params.get("operator"):
            qs = qs.filter(operator_id=operator)
        date_from, date_to = _date(params, "date_from"), _date(params, "date_to")
        if date_from or date_to:
            qs = qs.annotate(local_day=local_date())  # dates in each origin city
        if date_from:
            qs = qs.filter(local_day__gte=date_from)
        if date_to:
            qs = qs.filter(local_day__lte=date_to)
        return qs


class AdminTripDetailView(RetrieveAPIView):
    permission_classes = [IsAdministrator]
    serializer_class = AdminTripSerializer

    def get_queryset(self):
        return _trips()


class AdminTripCancelView(APIView):
    """POST /admin/trips/{id}/cancel/ {"reason": "..."} — full refunds to every
    paid passenger, same as an operator cancellation."""

    serializer_class = AdminTripSerializer
    permission_classes = [IsAdministrator]

    def post(self, request, pk):
        reason = (request.data.get("reason") or "").strip()
        if not reason:
            raise ValidationError({"reason": _("A reason is required.")})
        trip = services.cancel_trip(
            trip=get_object_or_404(Trip, pk=pk),
            reason=f"Cancelled by EASYTRIP: {reason}",
            actor=request.user,
        )
        return Response(AdminTripSerializer(_trips().get(pk=trip.pk)).data)
