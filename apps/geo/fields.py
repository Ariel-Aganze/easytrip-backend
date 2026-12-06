from __future__ import annotations

from drf_spectacular.utils import OpenApiTypes, extend_schema_field
from rest_framework import serializers

from .timezones import local_iso


@extend_schema_field(OpenApiTypes.DATETIME)
class LocalDateTimeField(serializers.Field):
    """Read-only: a trip timestamp in the origin city's local time.

    Use with source pointing at the Trip, e.g.
        departure_local = LocalDateTimeField(source="trip", attr="departure_datetime")
    """

    def __init__(self, *, attr: str = "departure_datetime", **kwargs):
        self.attr = attr
        kwargs["read_only"] = True
        super().__init__(**kwargs)

    def to_representation(self, trip):
        return local_iso(getattr(trip, self.attr), trip.route.origin.timezone)
