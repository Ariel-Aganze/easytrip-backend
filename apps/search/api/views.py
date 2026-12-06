from __future__ import annotations

from datetime import date as date_cls
from datetime import time
from decimal import Decimal, InvalidOperation
from uuid import UUID

from django.utils.translation import gettext as _
from drf_spectacular.utils import OpenApiParameter, OpenApiTypes, extend_schema
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from apps.common.pagination import DefaultPagination
from apps.trips.api.serializers import display_price
from apps.trips.api.views import _display_currency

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
            OpenApiParameter("vehicle_type", str, description="Codes, comma-separated (BUS,VAN)"),
            OpenApiParameter("operator", str, description="Operator UUIDs, comma-separated"),
            OpenApiParameter("depart_after", str, description="HH:MM, departure city local time"),
            OpenApiParameter("depart_before", str, description="HH:MM, departure city local time"),
            OpenApiParameter("min_price", str),
            OpenApiParameter("max_price", str),
            OpenApiParameter("amenities", str, description="All required, comma-separated"),
            OpenApiParameter("min_rating", str, description="Operator average, 0-5"),
            OpenApiParameter(
                "display_currency", str, description="Also show approximate prices in this code"
            ),
        ]
    )
    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request):
        params = request.query_params
        origin, destination, date_str = (
            params.get("origin"),
            params.get("destination"),
            params.get("date"),
        )
        if not (origin and destination and date_str):
            raise ValidationError(_("origin, destination and date are required."))
        try:
            day = date_cls.fromisoformat(date_str)
        except ValueError:
            raise ValidationError(_("date must be in YYYY-MM-DD format.")) from None
        try:
            passengers = int(params.get("passengers", "1"))
        except ValueError:
            raise ValidationError(_("passengers must be an integer.")) from None
        if passengers < 1:
            raise ValidationError(_("passengers must be at least 1."))

        sort = (params.get("sort") or services.RECOMMENDED).upper()
        if sort not in services.SORT_MODES:
            raise ValidationError(
                _("sort must be one of %(value1)s.") % {"value1": sorted(services.SORT_MODES)}
            )

        results = services.search(
            origin_id=origin,
            destination_id=destination,
            day=day,
            passengers=passengers,
            sort=sort,
            filters=_parse_filters(params),
        )
        display_currency = _display_currency(request)
        paginator = DefaultPagination()
        page = paginator.paginate_queryset(results, request, view=self)
        for row in page:
            row["display"] = display_price(Decimal(row["price"]), row["currency"], display_currency)
        return paginator.get_paginated_response(page)


def _csv(params, key) -> tuple[str, ...]:
    return tuple(v.strip() for v in params.get(key, "").split(",") if v.strip())


def _parse_filters(params) -> services.Filters:
    def as_time(key):
        raw = params.get(key)
        if not raw:
            return None
        try:
            return time.fromisoformat(raw)
        except ValueError:
            raise ValidationError({key: _("Use HH:MM.")}) from None

    def as_decimal(key, low=None, high=None):
        raw = params.get(key)
        if raw in (None, ""):
            return None
        try:
            value = Decimal(raw)
        except InvalidOperation:
            raise ValidationError({key: _("Must be a number.")}) from None
        if (low is not None and value < low) or (high is not None and value > high):
            raise ValidationError(
                {key: _("Must be between %(low)s and %(high)s.") % {"low": low, "high": high}}
            )
        return value

    filters = services.Filters(
        vehicle_types=tuple(c.upper() for c in _csv(params, "vehicle_type")),
        operator_ids=_csv(params, "operator"),
        depart_after=as_time("depart_after"),
        depart_before=as_time("depart_before"),
        min_price=as_decimal("min_price", low=0),
        max_price=as_decimal("max_price", low=0),
        amenities=tuple(a.upper() for a in _csv(params, "amenities")),
        min_rating=as_decimal("min_rating", low=0, high=5),
    )
    for oid in filters.operator_ids:
        try:
            UUID(oid)
        except ValueError:
            raise ValidationError(
                {"operator": _("%(oid)s is not a valid UUID.") % {"oid": repr(oid)}}
            ) from None
    return filters
