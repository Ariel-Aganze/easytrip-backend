"""Trip times are stored in UTC but searched, filtered and shown in the
departure city's local time (Goma UTC+2, Kinshasa UTC+1, Nairobi UTC+3)."""

from datetime import UTC, date, datetime, timedelta

import pytest
from rest_framework.test import APIClient

from apps.geo.models import City
from apps.payments.tests.test_money_flows import (  # noqa: F401
    _clear_redis,
    _paid_booking,
    _trip,
    operator,
)
from apps.trips.models import Trip

pytestmark = pytest.mark.django_db
UTC = UTC


def _at(trip, utc: datetime):
    Trip.objects.filter(pk=trip.pk).update(
        departure_datetime=utc, arrival_datetime=utc + timedelta(hours=4)
    )
    trip.refresh_from_db()
    return trip


def _search(day: date, **extra):
    goma, kigali = City.objects.get(name="Goma"), City.objects.get(name="Kigali")
    params = {"origin": goma.id, "destination": kigali.id, "date": day.isoformat(), **extra}
    return APIClient().get("/api/v1/search/trips/", params).data["results"]


def test_cities_are_seeded_with_their_zones():
    zones = dict(City.objects.values_list("name", "timezone"))
    assert zones["Goma"] == "Africa/Lubumbashi"
    assert zones["Kinshasa"] == "Africa/Kinshasa"
    assert zones["Nairobi"] == "Africa/Nairobi"


def test_late_evening_departure_is_found_on_the_local_day(operator):  # noqa: F811
    day = (datetime.now(UTC) + timedelta(days=3)).date()
    # 23:30 in Goma (UTC+2) = 21:30 UTC the same day; 00:30 Goma next day = 22:30 UTC today
    late = _at(_trip(operator, "TZ-1"), datetime(day.year, day.month, day.day, 21, 30, tzinfo=UTC))
    after_midnight = _at(
        _trip(operator, "TZ-2"), datetime(day.year, day.month, day.day, 22, 30, tzinfo=UTC)
    )

    today = {r["id"] for r in _search(day)}
    tomorrow = {r["id"] for r in _search(day + timedelta(days=1))}
    assert str(late.id) in today and str(late.id) not in tomorrow
    # UTC says "today", but in Goma it leaves at 00:30 tomorrow
    assert str(after_midnight.id) in tomorrow and str(after_midnight.id) not in today


def test_time_window_filter_uses_local_clock(operator):  # noqa: F811
    day = (datetime.now(UTC) + timedelta(days=3)).date()
    _at(
        _trip(operator, "TZ-3"), datetime(day.year, day.month, day.day, 5, 0, tzinfo=UTC)
    )  # 07:00 Goma
    assert len(_search(day, depart_after="06:30", depart_before="07:30")) == 1
    assert len(_search(day, depart_after="04:30", depart_before="05:30")) == 0  # 05:00 is UTC


def test_api_returns_local_departure_with_offset(operator):  # noqa: F811
    day = (datetime.now(UTC) + timedelta(days=3)).date()
    trip = _at(_trip(operator, "TZ-4"), datetime(day.year, day.month, day.day, 5, 0, tzinfo=UTC))
    row = _search(day)[0]
    assert row["timezone"] == "Africa/Lubumbashi"
    assert row["departure_local"] == f"{day.isoformat()}T07:00:00+02:00"
    detail = APIClient().get(f"/api/v1/trips/{trip.id}/").data
    assert detail["departure_local"].endswith("T07:00:00+02:00")

    booking = _paid_booking(trip)
    client = APIClient()
    client.force_authenticate(user=booking.customer)
    ticket = client.get("/api/v1/tickets/").data["results"][0]
    assert ticket["departure_local"].endswith("T07:00:00+02:00")
    assert client.get(f"/api/v1/bookings/{booking.id}/").data["departure_local"].endswith("+02:00")


def test_booking_sms_shows_local_departure_time(operator):  # noqa: F811
    from apps.notifications.models import Notification

    day = (datetime.now(UTC) + timedelta(days=3)).date()
    trip = _at(_trip(operator, "TZ-5"), datetime(day.year, day.month, day.day, 5, 0, tzinfo=UTC))
    _paid_booking(trip)
    sms = Notification.objects.filter(channel="SMS", event="BOOKING_CONFIRMED").latest("created_at")
    assert f"{day.isoformat()} 07:00" in sms.body
