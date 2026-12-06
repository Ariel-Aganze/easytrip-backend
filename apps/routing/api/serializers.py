from __future__ import annotations

from django.utils.translation import gettext as _
from rest_framework import serializers

from apps.geo.models import City

from ..models import Route


class RouteSerializer(serializers.ModelSerializer):
    origin = serializers.PrimaryKeyRelatedField(queryset=City.objects.filter(is_active=True))
    destination = serializers.PrimaryKeyRelatedField(queryset=City.objects.filter(is_active=True))
    origin_name = serializers.CharField(source="origin.name", read_only=True)
    destination_name = serializers.CharField(source="destination.name", read_only=True)
    label = serializers.SerializerMethodField()

    class Meta:
        model = Route
        fields = [
            "id",
            "origin",
            "destination",
            "origin_name",
            "destination_name",
            "label",
            "name",
            "distance_km",
            "estimated_duration_minutes",
            "is_active",
            "created_at",
        ]
        read_only_fields = ["id", "origin_name", "destination_name", "label", "created_at"]

    def get_label(self, obj: Route) -> str:
        return str(obj)

    def validate(self, attrs):
        origin = attrs.get("origin") or getattr(self.instance, "origin", None)
        destination = attrs.get("destination") or getattr(self.instance, "destination", None)
        if origin and destination and origin == destination:
            raise serializers.ValidationError(_("Origin and destination must be different."))
        return attrs
