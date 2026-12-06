from __future__ import annotations

from django.utils.translation import gettext as _
from rest_framework import serializers

from ..models import Driver, Seat, Vehicle, VehicleType


class VehicleTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = VehicleType
        fields = ["code", "name"]


class SeatSerializer(serializers.ModelSerializer):
    class Meta:
        model = Seat
        fields = ["id", "number", "row", "column", "seat_class", "is_active"]


class VehicleSerializer(serializers.ModelSerializer):
    vehicle_type = serializers.SlugRelatedField(
        slug_field="code", queryset=VehicleType.objects.filter(is_active=True)
    )
    amenities = serializers.ListField(child=serializers.CharField(), required=False, default=list)
    seat_count = serializers.IntegerField(source="seats.count", read_only=True)

    class Meta:
        model = Vehicle
        fields = [
            "id",
            "vehicle_type",
            "brand",
            "model_name",
            "registration_number",
            "capacity",
            "amenities",
            "seat_selection_mode",
            "status",
            "is_verified",
            "seat_count",
            "created_at",
        ]
        read_only_fields = ["id", "is_verified", "seat_count", "created_at"]

    def validate_amenities(self, value):
        # Canonical form so search filters match: ["ac", " Wifi"] -> ["AC", "WIFI"]
        return sorted({a.strip().upper() for a in value if a.strip()})


class SeatLayoutSerializer(serializers.Serializer):
    layout = serializers.ListField(
        child=serializers.ListField(child=serializers.CharField(allow_null=True, allow_blank=True))
    )

    def validate_layout(self, value):
        if not value:
            raise serializers.ValidationError(_("Layout cannot be empty."))
        return value


class DriverSerializer(serializers.ModelSerializer):
    license_valid = serializers.BooleanField(read_only=True)

    class Meta:
        model = Driver
        fields = [
            "id",
            "full_name",
            "phone_number",
            "license_number",
            "license_expiry",
            "license_valid",
            "status",
            "notes",
            "created_at",
        ]
        read_only_fields = ["id", "license_valid", "created_at"]
