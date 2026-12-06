from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from apps.fleet.models import VehicleType
from apps.geo.models import City

from .test_search import _operator, _trip, client  # noqa: F401

pytestmark = pytest.mark.django_db


@pytest.fixture
def three_trips():
    day = (datetime.now(UTC) + timedelta(days=3)).date()

    goma = ZoneInfo("Africa/Lubumbashi")  # filters use the origin city's clock

    def at(hour):
        return datetime(day.year, day.month, day.day, hour, 0, tzinfo=goma)

    bus = _trip(_operator("+243990000010", "BusCo", rating=4.5), "12.00", at(7), at(11))
    bus.vehicle.amenities = ["AC", "WIFI"]
    bus.vehicle.save()

    van = _trip(_operator("+243990000020", "VanCo", rating=3.0), "20.00", at(13), at(16))
    van.vehicle.vehicle_type = VehicleType.objects.get(code="MINIBUS")
    van.vehicle.amenities = ["AC"]
    van.vehicle.save()

    taxi = _trip(_operator("+243990000030", "TaxiCo"), "60.00", at(18), at(21))  # unrated
    taxi.vehicle.vehicle_type = VehicleType.objects.get(code="TAXI")
    taxi.vehicle.save()
    return day, bus, van, taxi


def _search(client, day, **filters):  # noqa: F811
    goma, kigali = City.objects.get(name="Goma"), City.objects.get(name="Kigali")
    params = {"origin": goma.id, "destination": kigali.id, "date": day.isoformat(), **filters}
    resp = client.get("/api/v1/search/trips/", params)
    return resp


def _ops(resp):
    return sorted(r["operator_name"] for r in resp.data["results"])


@pytest.mark.parametrize(
    "filters, expected",
    [
        ({}, ["BusCo", "TaxiCo", "VanCo"]),
        ({"vehicle_type": "bus"}, ["BusCo"]),
        ({"vehicle_type": "BUS,TAXI"}, ["BusCo", "TaxiCo"]),
        ({"depart_after": "12:00"}, ["TaxiCo", "VanCo"]),
        ({"depart_before": "14:00"}, ["BusCo", "VanCo"]),
        ({"depart_after": "12:00", "depart_before": "14:00"}, ["VanCo"]),
        ({"min_price": "15"}, ["TaxiCo", "VanCo"]),
        ({"max_price": "20"}, ["BusCo", "VanCo"]),
        ({"amenities": "ac"}, ["BusCo", "VanCo"]),
        ({"amenities": "AC,WIFI"}, ["BusCo"]),
        ({"min_rating": "4"}, ["BusCo"]),
        ({"vehicle_type": "TAXI", "min_rating": "1"}, []),
    ],
)
def test_filters(client, three_trips, filters, expected):  # noqa: F811
    day, *_ = three_trips
    resp = _search(client, day, **filters)
    assert resp.status_code == 200, resp.data
    assert _ops(resp) == expected


def test_operator_filter_and_result_fields(client, three_trips):  # noqa: F811
    day, bus, van, _ = three_trips
    resp = _search(client, day, operator=f"{bus.operator_id},{van.operator_id}")
    assert _ops(resp) == ["BusCo", "VanCo"]
    row = next(r for r in resp.data["results"] if r["operator_name"] == "BusCo")
    assert row["operator_id"] == str(bus.operator_id)
    assert row["vehicle_type_code"] == "BUS"
    assert row["amenities"] == ["AC", "WIFI"]


@pytest.mark.parametrize(
    "bad",
    [
        {"depart_after": "7am"},
        {"min_price": "cheap"},
        {"min_price": "-1"},
        {"min_rating": "6"},
        {"operator": "not-a-uuid"},
    ],
)
def test_invalid_filters_are_400(client, three_trips, bad):  # noqa: F811
    day, *_ = three_trips
    assert _search(client, day, **bad).status_code == 400


def test_vehicle_amenities_are_normalised(client):  # noqa: F811
    from rest_framework.test import APIClient

    op = _operator("+243990000040", "NormCo")
    api = APIClient()
    api.force_authenticate(user=op.user)
    resp = api.post(
        "/api/v1/fleet/vehicles/",
        {
            "vehicle_type": "BUS",
            "brand": "Y",
            "model_name": "Z",
            "registration_number": "NORM-1",
            "capacity": 10,
            "amenities": ["wifi", " ac ", "AC"],
        },
        format="json",
    )
    assert resp.status_code == 201, resp.data
    assert resp.data["amenities"] == ["AC", "WIFI"]
