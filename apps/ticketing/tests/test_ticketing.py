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
from apps.operators.models import Operator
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
def confirmed():
    customer = User.objects.create_user(
        phone_number="+243990000001", full_name="Traveler", password="str0ngPass!"
    )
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
        display_name="ABC Transport",
        country=Country.objects.get(code="CD"),
        status=Operator.Status.APPROVED,
    )
    vehicle = Vehicle.objects.create(
        operator=operator,
        vehicle_type=VehicleType.objects.get(code="BUS"),
        brand="Yutong",
        model_name="ZK",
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
    booking = booking_services.create_booking(
        customer=customer,
        trip=trip,
        passengers=[{"full_name": "Ariel", "seat_number": "2"}],
    )
    booking_services.confirm_booking(booking=booking)  # fires the signal -> issues tickets
    return {"customer": customer, "operator": operator, "trip": trip, "booking": booking}


def test_ticket_issued_on_confirmation(confirmed):
    tickets = Ticket.objects.filter(booking=confirmed["booking"])
    assert tickets.count() == 1
    ticket = tickets.first()
    assert ticket.status == Ticket.Status.VALID
    assert ticket.seat_number == "2"
    assert ticket.qr_token


def test_boarding_marks_used_and_blocks_reuse(client, confirmed):
    ticket = Ticket.objects.get(booking=confirmed["booking"])
    client.force_authenticate(user=confirmed["operator"].user)

    first = client.post(reverse("ticketing:validate"), {"qr_token": ticket.qr_token}, format="json")
    assert first.status_code == 200
    assert first.data["ticket"]["status"] == "USED"

    # Second scan is rejected
    second = client.post(
        reverse("ticketing:validate"), {"qr_token": ticket.qr_token}, format="json"
    )
    assert second.status_code == 400


def test_other_operator_cannot_check_in(client, confirmed):
    ticket = Ticket.objects.get(booking=confirmed["booking"])
    intruder = User.objects.create_user(
        phone_number="+243990000077", full_name="X", password="str0ngPass!", role=User.Role.OPERATOR
    )
    Operator.objects.create(
        user=intruder,
        operator_type=Operator.Type.COMPANY,
        legal_name="Z",
        display_name="Z",
        country=Country.objects.get(code="CD"),
        status=Operator.Status.APPROVED,
    )
    client.force_authenticate(user=intruder)
    resp = client.post(reverse("ticketing:validate"), {"qr_token": ticket.qr_token}, format="json")
    assert resp.status_code == 400


def test_manifest_lists_passengers(client, confirmed):
    client.force_authenticate(user=confirmed["operator"].user)
    resp = client.get(reverse("ticketing_operator:manifest", args=[confirmed["trip"].id]))
    assert resp.status_code == 200
    assert resp.data["passengers"][0]["seat_number"] == "2"


def test_cancel_marks_tickets_cancelled(confirmed):
    booking_services.cancel_booking(booking=confirmed["booking"])
    ticket = Ticket.objects.get(booking=confirmed["booking"])
    assert ticket.status == Ticket.Status.CANCELLED


def test_qr_endpoint_returns_svg(client, confirmed):
    ticket = Ticket.objects.get(booking=confirmed["booking"])
    client.force_authenticate(user=confirmed["customer"])
    resp = client.get(reverse("ticketing:qr", args=[ticket.id]))
    assert resp.status_code == 200
    assert resp["Content-Type"] == "image/svg+xml"
