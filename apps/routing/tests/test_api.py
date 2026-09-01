import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

from apps.geo.models import City, Country
from apps.operators.models import Operator
from apps.routing.models import Route

User = get_user_model()
pytestmark = pytest.mark.django_db


@pytest.fixture
def client():
    return APIClient()


def _make_operator(phone: str) -> Operator:
    user = User.objects.create_user(
        phone_number=phone, full_name="Op", password="str0ngPass!", role=User.Role.OPERATOR
    )
    return Operator.objects.create(
        user=user,
        operator_type=Operator.Type.COMPANY,
        legal_name="ABC",
        display_name="ABC",
        country=Country.objects.get(code="CD"),
        status=Operator.Status.APPROVED,
    )


@pytest.fixture
def operator():
    return _make_operator("+243990000010")


@pytest.fixture
def other_operator():
    return _make_operator("+243990000020")


@pytest.fixture
def cities():
    return {
        "goma": City.objects.get(name="Goma"),
        "kigali": City.objects.get(name="Kigali"),
    }


def test_create_cross_border_route(client, operator, cities):
    client.force_authenticate(user=operator.user)
    resp = client.post(
        reverse("routing:route-list"),
        {"origin": str(cities["goma"].id), "destination": str(cities["kigali"].id)},
        format="json",
    )
    assert resp.status_code == 201
    assert resp.data["label"] == "Goma → Kigali"


def test_route_endpoints_must_differ(client, operator, cities):
    client.force_authenticate(user=operator.user)
    resp = client.post(
        reverse("routing:route-list"),
        {"origin": str(cities["goma"].id), "destination": str(cities["goma"].id)},
        format="json",
    )
    assert resp.status_code == 400


def test_duplicate_route_rejected(client, operator, cities):
    Route.objects.create(operator=operator, origin=cities["goma"], destination=cities["kigali"])
    client.force_authenticate(user=operator.user)
    resp = client.post(
        reverse("routing:route-list"),
        {"origin": str(cities["goma"].id), "destination": str(cities["kigali"].id)},
        format="json",
    )
    assert resp.status_code == 400


def test_operator_cannot_see_others_routes(client, operator, other_operator, cities):
    Route.objects.create(
        operator=other_operator, origin=cities["goma"], destination=cities["kigali"]
    )
    client.force_authenticate(user=operator.user)
    resp = client.get(reverse("routing:route-list"))
    assert resp.status_code == 200
    assert len(resp.data["results"]) == 0
