# 📄 apps/refunds/tests/test_refunds.py   → NEW FILE
from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.bookings import services as booking_services
from apps.bookings.models import Booking
from apps.common.redis import get_redis
from apps.fleet.models import Seat, Vehicle, VehicleType
from apps.geo.models import City, Country
from apps.operators.models import Operator, PayoutAccount
from apps.payments.models import Payment
from apps.refunds import services
from apps.refunds.models import Refund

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


def _confirmed_booking(hours_from_now: int):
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
        display_name="ABC",
        country=Country.objects.get(code="CD"),
        status=Operator.Status.APPROVED,
    )
    PayoutAccount.objects.create(
        operator=operator,
        provider="MPESA",
        msisdn="+243990000010",
        account_name="ABC",
        currency_id="USD",
        is_default=True,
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
    from apps.routing.models import Route
    from apps.trips.models import Trip

    route = Route.objects.create(
        operator=operator,
        origin=City.objects.get(name="Goma"),
        destination=City.objects.get(name="Kigali"),
    )
    trip = Trip.objects.create(
        operator=operator,
        route=route,
        vehicle=vehicle,
        departure_datetime=timezone.now() + timedelta(hours=hours_from_now),
        price=Decimal("20.00"),
        currency_id="USD",
        total_seats=4,
        status=Trip.Status.PUBLISHED,
        published_at=timezone.now(),
    )
    booking = booking_services.create_booking(
        customer=customer, trip=trip, passengers=[{"full_name": "Ariel", "seat_number": "2"}]
    )
    Payment.objects.create(
        booking=booking,
        reference="PAY-TEST",
        provider="mock",
        network="MPESA",
        msisdn="+243990000001",
        amount=booking.ticket_total,
        currency_id="USD",
        status=Payment.Status.SUCCESS,
    )
    booking_services.confirm_booking(booking=booking)
    return customer, booking


def test_full_refund_when_cancelling_early(client):
    customer, booking = _confirmed_booking(hours_from_now=48)  # >= 24h -> 100%
    client.force_authenticate(user=customer)
    resp = client.post(reverse("refunds:request"), {"booking": str(booking.id)}, format="json")
    assert resp.status_code == 201
    assert resp.data["refund_percentage"] == "100.00"
    assert resp.data["refund_amount"] == "20.00"
    assert resp.data["status"] == "SUCCESS"
    booking.refresh_from_db()
    assert booking.status == Booking.Status.CANCELLED


def test_no_refund_when_too_late(client):
    customer, booking = _confirmed_booking(hours_from_now=1)  # < 2h -> 0%
    quote = services.compute_refund(booking=booking)
    assert quote["refund_percentage"] == Decimal("0.00")
    refund = services.request_refund(booking=booking)
    assert refund.refund_amount == Decimal("0.00")
    assert refund.status == Refund.Status.SUCCESS  # nothing to disburse


def test_partial_refund_tier(client):
    customer, booking = _confirmed_booking(hours_from_now=5)  # >=2h, <24h -> 50%
    refund = services.request_refund(booking=booking)
    assert refund.refund_percentage == Decimal("50.00")
    assert refund.refund_amount == Decimal("10.00")
    assert refund.operator_clawback == Decimal("9.00")  # 50% of $18
    assert refund.platform_adjustment == Decimal("1.00")  # 50% of $2


def test_duplicate_refund_rejected(client):
    customer, booking = _confirmed_booking(hours_from_now=48)
    services.request_refund(booking=booking)
    client.force_authenticate(user=customer)
    resp = client.post(reverse("refunds:request"), {"booking": str(booking.id)}, format="json")
    assert resp.status_code == 400


def test_quote_endpoint(client):
    customer, booking = _confirmed_booking(hours_from_now=48)
    client.force_authenticate(user=customer)
    resp = client.get(reverse("refunds:quote"), {"booking": str(booking.id)})
    assert resp.status_code == 200
    assert str(resp.data["refund_percentage"]) in ("100.00", "100.0", "100")
