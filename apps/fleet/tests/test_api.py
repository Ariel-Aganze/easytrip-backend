import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

from apps.fleet.models import Vehicle, VehicleType
from apps.geo.models import Country
from apps.operators.models import Operator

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


def test_vehicle_types_are_public(client):
    resp = client.get(reverse("fleet:vehicle-type-list"))
    assert resp.status_code == 200
    assert "BUS" in {t["code"] for t in resp.data}


def test_operator_creates_vehicle(client, operator):
    client.force_authenticate(user=operator.user)
    resp = client.post(
        reverse("fleet:vehicle-list"),
        {
            "vehicle_type": "BUS",
            "brand": "Yutong",
            "model_name": "ZK6122",
            "registration_number": "ABC-123",
            "capacity": 49,
        },
        format="json",
    )
    assert resp.status_code == 201
    assert Vehicle.objects.filter(operator=operator).count() == 1


def test_operator_cannot_see_others_vehicles(client, operator, other_operator):
    Vehicle.objects.create(
        operator=other_operator,
        vehicle_type=VehicleType.objects.get(code="BUS"),
        brand="B",
        model_name="M",
        registration_number="XYZ-999",
        capacity=20,
    )
    client.force_authenticate(user=operator.user)
    resp = client.get(reverse("fleet:vehicle-list"))
    assert resp.status_code == 200
    assert len(resp.data["results"]) == 0


def test_configure_seats_syncs_capacity(client, operator):
    client.force_authenticate(user=operator.user)
    vehicle = Vehicle.objects.create(
        operator=operator,
        vehicle_type=VehicleType.objects.get(code="MINIBUS"),
        brand="Toyota",
        model_name="Hiace",
        registration_number="MNB-1",
        capacity=1,
    )
    layout = [["1", "2", None, "3", "4"], ["5", "6", None, "7", "8"]]
    resp = client.post(
        reverse("fleet:vehicle-seats", args=[vehicle.id]), {"layout": layout}, format="json"
    )
    assert resp.status_code == 200
    assert len(resp.data) == 8
    vehicle.refresh_from_db()
    assert vehicle.capacity == 8
    assert vehicle.seats.count() == 8
