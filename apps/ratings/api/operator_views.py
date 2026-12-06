from __future__ import annotations

from decimal import Decimal

from django.db.models import Avg, Count
from django.utils.translation import gettext as _
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.generics import ListAPIView
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.permissions import IsOperator
from apps.geo.fields import LocalDateTimeField
from apps.operators.selectors import require_operator

from ..models import Review


def short_name(full_name: str) -> str:
    """'Ariel Aganze Kulimushi' -> 'Ariel K.' (operators don't need full names)."""
    parts = full_name.split()
    if not parts:
        return ""
    return parts[0] if len(parts) == 1 else f"{parts[0]} {parts[-1][0]}."


class OperatorReviewSerializer(serializers.ModelSerializer):
    rating = serializers.IntegerField(source="overall_rating")
    punctuality = serializers.IntegerField(source="punctuality_rating", allow_null=True)
    service = serializers.IntegerField(source="service_rating", allow_null=True)
    vehicle = serializers.IntegerField(source="vehicle_rating", allow_null=True)
    passenger_name = serializers.SerializerMethodField()
    trip_label = serializers.SerializerMethodField()
    departure_datetime = serializers.DateTimeField(source="trip.departure_datetime")
    departure_local = LocalDateTimeField(source="trip")

    class Meta:
        model = Review
        fields = [
            "id",
            "rating",
            "punctuality",
            "service",
            "vehicle",
            "comment",
            "passenger_name",
            "trip_label",
            "departure_datetime",
            "departure_local",
            "created_at",
        ]
        read_only_fields = fields

    def get_passenger_name(self, obj) -> str:
        return short_name(obj.customer.full_name)

    def get_trip_label(self, obj) -> str:
        route = obj.trip.route
        return f"{route.origin.name} → {route.destination.name}"


def _published_reviews(operator):
    return Review.objects.filter(operator=operator, is_published=True)


class OperatorOwnReviewsView(ListAPIView):
    """GET /operator/reviews/?rating=1..5 — published reviews about my operator."""

    permission_classes = [IsOperator]
    serializer_class = OperatorReviewSerializer

    def get_queryset(self):
        qs = (
            _published_reviews(require_operator(self.request.user))
            .select_related("customer", "trip__route__origin", "trip__route__destination")
            .order_by("-created_at")
        )
        if rating := self.request.query_params.get("rating"):
            if rating not in {"1", "2", "3", "4", "5"}:
                raise ValidationError({"rating": _("Must be 1-5.")})
            qs = qs.filter(overall_rating=int(rating))
        return qs


def _avg(value) -> str | None:
    return None if value is None else str(Decimal(str(value)).quantize(Decimal("0.01")))


def rating_summary(operator) -> dict:
    reviews = _published_reviews(operator)
    agg = reviews.aggregate(
        average=Avg("overall_rating"),
        count=Count("id"),
        punctuality=Avg("punctuality_rating"),
        service=Avg("service_rating"),
        vehicle=Avg("vehicle_rating"),
    )
    distribution = {str(star): 0 for star in range(5, 0, -1)}
    for row in reviews.values("overall_rating").annotate(n=Count("id")).order_by():
        distribution[str(row["overall_rating"])] = row["n"]
    return {
        "average": _avg(agg["average"]) or "0.00",
        "count": agg["count"],
        "punctuality": _avg(agg["punctuality"]),
        "service": _avg(agg["service"]),
        "vehicle": _avg(agg["vehicle"]),
        "distribution": distribution,
    }


class OperatorRatingSummaryView(APIView):
    """GET /operator/rating-summary/ — average, per-criterion averages, star distribution."""

    permission_classes = [IsOperator]

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request):
        return Response(rating_summary(require_operator(request.user)))
