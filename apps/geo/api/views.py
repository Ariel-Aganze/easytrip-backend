from __future__ import annotations

from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework.permissions import AllowAny
from rest_framework.viewsets import ReadOnlyModelViewSet

from ..selectors import active_cities, active_countries, active_currencies
from .serializers import CitySerializer, CountrySerializer, CurrencySerializer


class CurrencyViewSet(ReadOnlyModelViewSet):
    lookup_field = "code"  # natural key (primary key is the code)
    permission_classes = [AllowAny]
    serializer_class = CurrencySerializer
    pagination_class = None  # small fixed list

    def get_queryset(self):
        return active_currencies()


class CountryViewSet(ReadOnlyModelViewSet):
    permission_classes = [AllowAny]
    serializer_class = CountrySerializer
    lookup_field = "code"
    pagination_class = None

    def get_queryset(self):
        return active_countries()


@extend_schema_view(
    list=extend_schema(
        parameters=[
            OpenApiParameter("country", str, description="Filter by ISO country code, e.g. CD"),
        ]
    )
)
class CityViewSet(ReadOnlyModelViewSet):
    permission_classes = [AllowAny]
    serializer_class = CitySerializer

    def get_queryset(self):
        return active_cities(country_code=self.request.query_params.get("country"))
