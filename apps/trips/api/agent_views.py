"""Boarding staff: the day's trips for the operators an agent works for
(SRS §19: passengers expected / boarded / absent)."""

from __future__ import annotations

from datetime import date

from django.db.models import Count, Q
from django.utils import timezone
from django.utils.translation import gettext as _
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.generics import ListAPIView

from apps.common.permissions import IsAgent
from apps.geo.fields import LocalDateTimeField
from apps.geo.timezones import local_date
from apps.operators.selectors import operators_for_agent

from ..models import Trip


class AgentTripSerializer(serializers.ModelSerializer):
    operator_name = serializers.CharField(source="operator.display_name")
    route_label = serializers.SerializerMethodField()
    vehicle_registration = serializers.CharField(source="vehicle.registration_number")
    driver_name = serializers.CharField(source="driver.full_name", default=None)
    timezone = serializers.CharField(source="route.origin.timezone")
    departure_local = LocalDateTimeField(source="*")
    tickets_total = serializers.IntegerField()
    tickets_boarded = serializers.IntegerField()

    class Meta:
        model = Trip
        fields = [
            "id",
            "operator",
            "operator_name",
            "route_label",
            "vehicle_registration",
            "driver_name",
            "departure_datetime",
            "departure_local",
            "timezone",
            "status",
            "total_seats",
            "seats_booked",
            "tickets_total",
            "tickets_boarded",
        ]
        read_only_fields = fields

    def get_route_label(self, obj) -> str:
        return f"{obj.route.origin.name} → {obj.route.destination.name}"


class AgentTripListView(ListAPIView):
    """GET /agent/trips/?date=YYYY-MM-DD (local date in the departure city;
    default today in UTC terms of the server's day)."""

    permission_classes = [IsAgent]
    serializer_class = AgentTripSerializer
    pagination_class = None  # one day's departures

    def get_queryset(self):
        raw = self.request.query_params.get("date")
        try:
            day = date.fromisoformat(raw) if raw else timezone.localdate()
        except ValueError:
            raise ValidationError({"date": _("Use YYYY-MM-DD.")}) from None
        return (
            Trip.objects.filter(
                operator__in=operators_for_agent(self.request.user),
                status__in=[Trip.Status.PUBLISHED, Trip.Status.COMPLETED],
            )
            .annotate(local_day=local_date())
            .filter(local_day=day)
            .select_related("operator", "route__origin", "route__destination", "vehicle", "driver")
            .annotate(
                tickets_total=Count("tickets", filter=~Q(tickets__status="CANCELLED")),
                tickets_boarded=Count("tickets", filter=Q(tickets__status="USED")),
            )
            .order_by("departure_datetime")
        )
