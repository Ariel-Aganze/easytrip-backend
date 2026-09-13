from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.fleet.models import Vehicle, VehicleType
from apps.geo.models import City, Country
from apps.operators.models import Operator
from apps.ratings.models import OperatorRating
from apps.routing.models import Route
from apps.trips.models import Trip

User = get_user_model()
pytestmark = pytest.mark.django_db


@pytest.fixture
def client():
    return APIClient()


def _operator(phone, name, rating=None):
    user = User.objects.create_user(
        phone_number=phone, full_name="Op", password="str0ngPass!", role=User.Role.OPERATOR
    )
    operator = Operator.objects.create(
        user=user,
        operator_type=Operator.Type.COMPANY,
        legal_name=name,
        display_name=name,
        country=Country.objects.get(code="CD"),
        status=Operator.Status.APPROVED,
    )
    if rating is not None:
        OperatorRating.objects.create(operator=operator, average=Decimal(str(rating)), count=10)
    return operator


def _trip(operator, price, dep, arr):
    goma, kigali = City.objects.get(name="Goma"), City.objects.get(name="Kigali")
    vehicle = Vehicle.objects.create(
        operator=operator,
        vehicle_type=VehicleType.objects.get(code="BUS"),
        brand="Y",
        model_name="Z",
        registration_number=f"REG-{operator.display_name}",
        capacity=40,
    )
    route = Route.objects.create(operator=operator, origin=goma, destination=kigali)
    return Trip.objects.create(
        operator=operator,
        route=route,
        vehicle=vehicle,
        departure_datetime=dep,
        arrival_datetime=arr,
        price=Decimal(price),
        currency_id="USD",
        total_seats=40,
        status=Trip.Status.PUBLISHED,
        published_at=timezone.now(),
    )


@pytest.fixture
def two_trips():
    dep = timezone.now() + timedelta(days=2)
    # A: cheaper ($12), slower (5h), low rating (3.0)
    a = _trip(
        _operator("+243990000010", "Cheap Slow", rating=3.0), "12.00", dep, dep + timedelta(hours=5)
    )
    # B: pricier ($20), faster (3h), high rating (5.0)
    b = _trip(
        _operator("+243990000020", "Fast Rated", rating=5.0), "20.00", dep, dep + timedelta(hours=3)
    )
    return dep.date(), a, b


def _params(day, sort):
    goma, kigali = City.objects.get(name="Goma"), City.objects.get(name="Kigali")
    return {
        "origin": str(goma.id),
        "destination": str(kigali.id),
        "date": day.isoformat(),
        "sort": sort,
    }


def test_cheapest_first(client, two_trips):
    day, a, b = two_trips
    resp = client.get(reverse("search:trips"), _params(day, "CHEAPEST"))
    assert resp.status_code == 200
    assert resp.data["results"][0]["price"] == "12.00"


def test_fastest_first(client, two_trips):
    day, a, b = two_trips
    resp = client.get(reverse("search:trips"), _params(day, "FASTEST"))
    assert resp.data["results"][0]["duration_minutes"] == 180


def test_highest_rated_first(client, two_trips):
    day, a, b = two_trips
    resp = client.get(reverse("search:trips"), _params(day, "HIGHEST_RATED"))
    assert resp.data["results"][0]["rating_average"] == 5.0


def test_recommended_has_scores(client, two_trips):
    day, a, b = two_trips
    resp = client.get(reverse("search:trips"), _params(day, "RECOMMENDED"))
    scores = [r["score"] for r in resp.data["results"]]
    assert scores == sorted(scores, reverse=True)  # descending by score


def test_search_requires_params(client):
    assert client.get(reverse("search:trips")).status_code == 400
