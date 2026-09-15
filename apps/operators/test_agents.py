from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.bookings import services as booking_services
from apps.common.redis import get_redis
from apps.fleet.models import Seat, Vehicle, VehicleType
from apps.geo.models import City, Country
from apps.operators.models import AgentMembership, Operator
from apps.routing.models import Route
from apps.ticketing.models import Ticket
from apps.trips.models import Trip

User = get_user_model()
pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _clear_redis():
    get_redis().flushall()
    yield
    get_redis().flushall()


@pytest.fixture
def client():
    return APIClient()


@pytest.fixture
def scene():
    op_user = User.objects.create_user(
        phone_number="+243990000010",
        full_name="Op",
        password="str0ngPass!",
        role=User.Role.OPERATOR,
    )
    operator = Operator.objects.create(
        user=op_user,
        operator_type=Operator.Type.COMPANY,
        legal_name="ABC",
        display_name="ABC",
        country=Country.objects.get(code="CD"),
        status=Operator.Status.APPROVED,
    )
    vehicle = Vehicle.objects.create(
        operator=operator,
        vehicle_type=VehicleType.objects.get(code="BUS"),
        brand="Y",
        model_name="Z",
        registration_number="ABC-123",
        capacity=4,
        seat_selection_mode=Vehicle.SeatSelectionMode.FREE,
    )
    for i, n in enumerate(["1", "2", "3", "4"]):
        Seat.objects.create(vehicle=vehicle, number=n, row=i, column=0)
    route = Route.objects.create(
        operator=operator,
        origin=City.objects.get(name="Goma"),
        destination=City.objects.get(name="Kigali"),
    )
    trip = Trip.objects.create(
        operator=operator,
        route=route,
        vehicle=vehicle,
        departure_datetime=timezone.now() + timedelta(days=2),
        price=Decimal("20.00"),
        currency_id="USD",
        total_seats=4,
        status=Trip.Status.PUBLISHED,
        published_at=timezone.now(),
    )
    customer = User.objects.create_user(
        phone_number="+243990000001", full_name="Trav", password="str0ngPass!"
    )
    booking = booking_services.create_booking(
        customer=customer, trip=trip, passengers=[{"full_name": "A", "seat_number": "2"}]
    )
    booking_services.confirm_booking(booking=booking)
    agent = User.objects.create_user(
        phone_number="+243990000030", full_name="Agent", password="str0ngPass!"
    )
    return {
        "operator": operator,
        "trip": trip,
        "agent": agent,
        "ticket": Ticket.objects.get(booking=booking),
    }


def test_operator_adds_agent_sets_role(client, scene):
    client.force_authenticate(user=scene["operator"].user)
    resp = client.post(
        reverse("operators_agents:list-create"), {"phone_number": "+243990000030"}, format="json"
    )
    assert resp.status_code == 201
    scene["agent"].refresh_from_db()
    assert scene["agent"].role == User.Role.AGENT


def test_add_unknown_phone_rejected(client, scene):
    client.force_authenticate(user=scene["operator"].user)
    resp = client.post(
        reverse("operators_agents:list-create"), {"phone_number": "+243999999999"}, format="json"
    )
    assert resp.status_code == 400


def test_unlinked_agent_cannot_scan(client, scene):
    client.force_authenticate(user=scene["agent"])
    resp = client.post(
        reverse("ticketing:validate"), {"qr_token": scene["ticket"].qr_token}, format="json"
    )
    assert resp.status_code == 400


def test_linked_agent_can_scan(client, scene):
    AgentMembership.objects.create(operator=scene["operator"], user=scene["agent"])
    scene["agent"].role = User.Role.AGENT
    scene["agent"].save(update_fields=["role"])
    client.force_authenticate(user=scene["agent"])
    resp = client.post(
        reverse("ticketing:validate"), {"qr_token": scene["ticket"].qr_token}, format="json"
    )
    assert resp.status_code == 200
    scene["ticket"].refresh_from_db()
    assert scene["ticket"].status == Ticket.Status.USED


def test_revoke_blocks_scanning_and_reverts_role(client, scene):
    from apps.operators import services as op_services

    membership = op_services.add_agent(
        operator=scene["operator"], phone_number="+243990000030", added_by=scene["operator"].user
    )
    op_services.revoke_agent(operator=scene["operator"], membership=membership)
    scene["agent"].refresh_from_db()
    assert scene["agent"].role == User.Role.CUSTOMER
    client.force_authenticate(user=scene["agent"])
    resp = client.post(
        reverse("ticketing:validate"), {"qr_token": scene["ticket"].qr_token}, format="json"
    )
    assert resp.status_code == 400


def test_agent_lists_their_operators(client, scene):
    AgentMembership.objects.create(operator=scene["operator"], user=scene["agent"])
    client.force_authenticate(user=scene["agent"])
    resp = client.get(reverse("agent:operators"))
    assert resp.status_code == 200
    assert any(o["display_name"] == "ABC" for o in resp.data)
