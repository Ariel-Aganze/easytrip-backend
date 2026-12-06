"""Local-time helpers: trips are stored in UTC and shown/filtered in the
departure city's own time zone."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from django.db.models import DateField, DateTimeField, F, Func, TimeField
from django.db.models.functions import Cast


def to_local(dt: datetime | None, tz_name: str) -> datetime | None:
    return dt.astimezone(ZoneInfo(tz_name)) if dt else None


def local_iso(dt: datetime | None, tz_name: str) -> str | None:
    """'2026-11-25T07:00:00+02:00': wall-clock time in the city, with its offset."""
    local = to_local(dt, tz_name)
    return local.isoformat() if local else None


def _local_timestamp(field: str, tz_field: str):
    # PostgreSQL: timezone(zone, timestamptz) -> local timestamp (no zone)
    return Func(F(tz_field), F(field), function="timezone", output_field=DateTimeField())


def local_date(field: str = "departure_datetime", tz_field: str = "route__origin__timezone"):
    """SQL expression: the departure's calendar date in the origin city."""
    return Cast(_local_timestamp(field, tz_field), DateField())


def local_time(field: str = "departure_datetime", tz_field: str = "route__origin__timezone"):
    """SQL expression: the departure's wall-clock time in the origin city."""
    return Cast(_local_timestamp(field, tz_field), TimeField())
