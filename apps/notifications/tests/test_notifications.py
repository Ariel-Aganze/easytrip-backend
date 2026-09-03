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
from apps.notifications.models import Notification, NotificationPreference
from apps.operators.models import Operator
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


def _confirm_booking(customer):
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
    booking = booking_services.create_booking(
        customer=customer, trip=trip, passengers=[{"full_name": "Ariel", "seat_number": "2"}]
    )
    booking_services.confirm_booking(booking=booking)
    return booking


def test_confirmation_sends_email_and_sms(client):
    customer = User.objects.create_user(
        phone_number="+243990000001",
        full_name="Traveler",
        email="traveler@example.com",
        password="str0ngPass!",
    )
    booking = _confirm_booking(customer)
    notifications = Notification.objects.filter(user=customer, event="BOOKING_CONFIRMED")
    channels = {n.channel for n in notifications}
    assert channels == {"EMAIL", "SMS"}
    assert all(n.status == "SENT" for n in notifications)
    assert booking.reference in notifications.first().body


def test_dispatch_is_idempotent(client):
    customer = User.objects.create_user(
        phone_number="+243990000001", full_name="T", email="t@example.com", password="str0ngPass!"
    )
    booking = _confirm_booking(customer)
    # re-fire confirmation signal path
    booking_services.confirm_booking(booking=booking)
    assert (
        Notification.objects.filter(
            user=customer, event="BOOKING_CONFIRMED", channel="EMAIL"
        ).count()
        == 1
    )


def test_preference_disables_channel(client):
    customer = User.objects.create_user(
        phone_number="+243990000001", full_name="T", email="t@example.com", password="str0ngPass!"
    )
    NotificationPreference.objects.create(user=customer, sms_enabled=False)
    _confirm_booking(customer)
    channels = set(Notification.objects.filter(user=customer).values_list("channel", flat=True))
    assert channels == {"EMAIL"}  # SMS suppressed


def test_preferences_endpoint(client):
    customer = User.objects.create_user(
        phone_number="+243990000001", full_name="T", password="str0ngPass!"
    )
    client.force_authenticate(user=customer)
    resp = client.put(
        reverse("notifications:preferences"),
        {"sms_enabled": False, "language": "fr"},
        format="json",
    )
    assert resp.status_code == 200
    assert resp.data["sms_enabled"] is False
    assert resp.data["language"] == "fr"
