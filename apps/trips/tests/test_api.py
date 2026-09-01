from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.fleet.models import Vehicle, VehicleType
from apps.geo.models import City, Country
from apps.operators.models import Operator
from apps.routing.models import Route
from apps.trips.models import Trip

User = get_user_model()
pytestmark = pytest.mark.django_db


@pytest.fixture
def client():
    return APIClient()


def _operator(phone: str, status=Operator.Status.APPROVED) -> Operator:
    user = User.objects.create_user(
        phone_number=phone, full_name="Op", password="str0ngPass!", role=User.Role.OPERATOR
    )
    return Operator.objects.create(
        user=user,
        operator_type=Operator.Type.COMPANY,
        legal_name="ABC",
        display_name="ABC Transport",
        country=Country.objects.get(code="CD"),
        status=status,
    )


@pytest.fixture
def setup(client):
    operator = _operator("+243990000010")
    vehicle = Vehicle.objects.create(
        operator=operator,
        vehicle_type=VehicleType.objects.get(code="BUS"),
        brand="Yutong",
        model_name="ZK",
        registration_number="ABC-123",
        capacity=49,
        status=Vehicle.Status.ACTIVE,
    )
    goma = City.objects.get(name="Goma")
    kigali = City.objects.get(name="Kigali")
    route = Route.objects.create(operator=operator, origin=goma, destination=kigali)
    return {
        "operator": operator,
        "vehicle": vehicle,
        "route": route,
        "goma": goma,
        "kigali": kigali,
    }


def _create_trip_payload(setup, when):
    return {
        "route": str(setup["route"].id),
        "vehicle": str(setup["vehicle"].id),
        "departure_datetime": when.isoformat(),
        "price": "20.00",
        "currency": "USD",
    }


def test_operator_creates_and_publishes_trip(client, setup):
    client.force_authenticate(user=setup["operator"].user)
    when = timezone.now() + timedelta(days=3)
    create = client.post(
        reverse("trips_operator:operator-trip-list"),
        _create_trip_payload(setup, when),
        format="json",
    )
    assert create.status_code == 201
    trip_id = create.data["id"]
    assert create.data["status"] == "DRAFT"

    publish = client.post(reverse("trips_operator:operator-trip-publish", args=[trip_id]))
    assert publish.status_code == 200
    assert publish.data["status"] == "PUBLISHED"
    assert publish.data["total_seats"] == 49
    assert publish.data["seats_available"] == 49


def test_unapproved_operator_cannot_publish(client, setup):
    operator = setup["operator"]
    operator.status = Operator.Status.PENDING
    operator.save()
    client.force_authenticate(user=operator.user)
    when = timezone.now() + timedelta(days=3)
    trip = Trip.objects.create(
        operator=operator,
        route=setup["route"],
        vehicle=setup["vehicle"],
        departure_datetime=when,
        price="20.00",
        currency_id="USD",
        total_seats=49,
    )
    resp = client.post(reverse("trips_operator:operator-trip-publish", args=[trip.id]))
    assert resp.status_code == 400


def test_public_search_finds_published_trip(client, setup):
    when = timezone.now() + timedelta(days=3)
    Trip.objects.create(
        operator=setup["operator"],
        route=setup["route"],
        vehicle=setup["vehicle"],
        departure_datetime=when,
        price="20.00",
        currency_id="USD",
        total_seats=49,
        status=Trip.Status.PUBLISHED,
        published_at=timezone.now(),
    )
    resp = client.get(
        reverse("trips:search"),
        {
            "origin": str(setup["goma"].id),
            "destination": str(setup["kigali"].id),
            "date": when.date().isoformat(),
            "passengers": 2,
        },
    )
    assert resp.status_code == 200
    results = resp.data["results"]
    assert len(results) == 1
    assert results[0]["operator_name"] == "ABC Transport"
    assert results[0]["seats_available"] == 49


def test_search_requires_parameters(client):
    assert client.get(reverse("trips:search")).status_code == 400


def test_draft_trip_not_in_search(client, setup):
    when = timezone.now() + timedelta(days=3)
    Trip.objects.create(
        operator=setup["operator"],
        route=setup["route"],
        vehicle=setup["vehicle"],
        departure_datetime=when,
        price="20.00",
        currency_id="USD",
        total_seats=49,
        status=Trip.Status.DRAFT,
    )
    resp = client.get(
        reverse("trips:search"),
        {
            "origin": str(setup["goma"].id),
            "destination": str(setup["kigali"].id),
            "date": when.date().isoformat(),
        },
    )
    assert resp.status_code == 200
    assert len(resp.data["results"]) == 0
