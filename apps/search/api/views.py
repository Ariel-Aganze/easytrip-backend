from __future__ import annotations

from datetime import date as date_cls

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from apps.common.pagination import DefaultPagination

from .. import services


class TripSearchView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        parameters=[
            OpenApiParameter("origin", str, required=True, description="Origin city UUID"),
            OpenApiParameter(
                "destination", str, required=True, description="Destination city UUID"
            ),
            OpenApiParameter("date", str, required=True, description="Departure date, YYYY-MM-DD"),
            OpenApiParameter("passengers", int, description="Seats needed (default 1)"),
            OpenApiParameter(
                "sort", str, description="CHEAPEST | FASTEST | HIGHEST_RATED | RECOMMENDED"
            ),
        ]
    )
    def get(self, request):
        params = request.query_params
        origin, destination, date_str = (
            params.get("origin"),
            params.get("destination"),
            params.get("date"),
        )
        if not (origin and destination and date_str):
            raise ValidationError("origin, destination and date are required.")
        try:
            day = date_cls.fromisoformat(date_str)
        except ValueError:
            raise ValidationError("date must be in YYYY-MM-DD format.") from None
        try:
            passengers = int(params.get("passengers", "1"))
        except ValueError:
            raise ValidationError("passengers must be an integer.") from None
        if passengers < 1:
            raise ValidationError("passengers must be at least 1.")

        sort = (params.get("sort") or services.RECOMMENDED).upper()
        if sort not in services.SORT_MODES:
            raise ValidationError(f"sort must be one of {sorted(services.SORT_MODES)}.")

        results = services.search(
            origin_id=origin, destination_id=destination, day=day, passengers=passengers, sort=sort
        )
        paginator = DefaultPagination()
        page = paginator.paginate_queryset(results, request, view=self)
        return paginator.get_paginated_response(page)
