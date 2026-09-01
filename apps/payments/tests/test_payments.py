import hashlib
import hmac
import json
from datetime import timedelta
from decimal import Decimal

import pytest
from django.conf import settings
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
from apps.payments.models import Payment, Payout
from apps.routing.models import Route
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
def customer():
    return User.objects.create_user(
        phone_number="+243990000001", full_name="Traveler", password="str0ngPass!"
    )


@pytest.fixture
def booking(customer):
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
    return booking_services.create_booking(
        customer=customer, trip=trip, passengers=[{"full_name": "Ariel", "seat_number": "2"}]
    )


def _sign(body: bytes) -> str:
    return hmac.new(settings.PAYMENTS_WEBHOOK_SECRET.encode(), body, hashlib.sha256).hexdigest()


def _initiate(client, customer, booking):
    client.force_authenticate(user=customer)
    return client.post(
        reverse("payments:initiate"),
        {"booking": str(booking.id), "network": "MPESA", "msisdn": "+243990000001"},
        format="json",
    )


def test_initiate_creates_pending_payment(client, customer, booking):
    resp = _initiate(client, customer, booking)
    assert resp.status_code == 201
    assert resp.data["status"] == "PENDING"
    assert resp.data["amount"] == "20.00"


def test_webhook_success_confirms_booking_and_pays_operator(client, customer, booking):
    ref = _initiate(client, customer, booking).data["reference"]
    payload = {"event_id": "evt_1", "kind": "payment", "reference": ref, "status": "SUCCESS"}
    body = json.dumps(payload).encode()

    resp = client.post(
        reverse("payments:webhook", args=["mock"]),
        data=body,
        content_type="application/json",
        HTTP_X_SIGNATURE=_sign(body),
    )
    assert resp.status_code == 200
    assert resp.data["status"] == "processed"

    booking.refresh_from_db()
    assert booking.status == Booking.Status.CONFIRMED
    assert Payment.objects.get(reference=ref).status == Payment.Status.SUCCESS
    payout = Payout.objects.get(booking=booking)
    assert payout.status == Payout.Status.SUCCESS
    assert payout.amount == booking.operator_amount  # the $18 share


def test_webhook_is_idempotent(client, customer, booking):
    ref = _initiate(client, customer, booking).data["reference"]
    payload = {"event_id": "evt_dup", "kind": "payment", "reference": ref, "status": "SUCCESS"}
    body = json.dumps(payload).encode()
    headers = {"content_type": "application/json", "HTTP_X_SIGNATURE": _sign(body)}

    first = client.post(reverse("payments:webhook", args=["mock"]), data=body, **headers)
    second = client.post(reverse("payments:webhook", args=["mock"]), data=body, **headers)
    assert first.data["status"] == "processed"
    assert second.data["status"] == "duplicate"


def test_webhook_rejects_bad_signature(client, customer, booking):
    _initiate(client, customer, booking)
    body = json.dumps(
        {"event_id": "e", "kind": "payment", "reference": "x", "status": "SUCCESS"}
    ).encode()
    resp = client.post(
        reverse("payments:webhook", args=["mock"]),
        data=body,
        content_type="application/json",
        HTTP_X_SIGNATURE="wrong",
    )
    assert resp.status_code == 400


def test_cannot_pay_confirmed_booking(client, customer, booking):
    # Confirm it first, then a second payment attempt must fail.
    ref = _initiate(client, customer, booking).data["reference"]
    body = json.dumps(
        {"event_id": "evt_2", "kind": "payment", "reference": ref, "status": "SUCCESS"}
    ).encode()
    client.post(
        reverse("payments:webhook", args=["mock"]),
        data=body,
        content_type="application/json",
        HTTP_X_SIGNATURE=_sign(body),
    )

    resp = _initiate(client, customer, booking)
    assert resp.status_code == 400
