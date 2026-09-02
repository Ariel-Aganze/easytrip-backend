from __future__ import annotations

from rest_framework import serializers

from apps.bookings.models import Booking

from ..models import Review


class ReviewCreateSerializer(serializers.Serializer):
    booking = serializers.PrimaryKeyRelatedField(queryset=Booking.objects.all())
    overall_rating = serializers.IntegerField(min_value=1, max_value=5)
    punctuality_rating = serializers.IntegerField(
        min_value=1, max_value=5, required=False, allow_null=True
    )
    service_rating = serializers.IntegerField(
        min_value=1, max_value=5, required=False, allow_null=True
    )
    vehicle_rating = serializers.IntegerField(
        min_value=1, max_value=5, required=False, allow_null=True
    )
    comment = serializers.CharField(required=False, allow_blank=True)


class ReviewSerializer(serializers.ModelSerializer):
    reviewer_name = serializers.CharField(source="customer.full_name", read_only=True)

    class Meta:
        model = Review
        fields = [
            "id",
            "operator",
            "trip",
            "reviewer_name",
            "overall_rating",
            "punctuality_rating",
            "service_rating",
            "vehicle_rating",
            "comment",
            "created_at",
        ]
        read_only_fields = fields
