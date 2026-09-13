from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from apps.bookings import services as booking_services
from apps.bookings.models import Booking
from apps.bookings.tasks import expire_stale_bookings_task
from apps.common.redis import get_redis
from apps.fleet.models import Seat, Vehicle, VehicleType
from apps.geo.models import City, Country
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


def test_celery_app_is_importable():
    from config import celery_app

    assert celery_app.main == "easytrip"


def test_expire_task_marks_stale_pending_bookings():
    customer = User.objects.create_user(
        phone_number="+243990000001", full_name="T", password="str0ngPass!"
    )
    op = User.objects.create_user(
        phone_number="+243990000010",
        full_name="Op",
        password="str0ngPass!",
        role=User.Role.OPERATOR,
    )
    operator = Operator.objects.create(
        user=op,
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
    booking = booking_services.create_booking(
        customer=customer, trip=trip, passengers=[{"full_name": "A", "seat_number": "1"}]
    )
    booking.hold_expires_at = timezone.now() - timedelta(minutes=1)  # hold has lapsed
    booking.save(update_fields=["hold_expires_at"])

    expire_stale_bookings_task()  # EAGER in tests

    booking.refresh_from_db()
    assert booking.status == Booking.Status.EXPIRED
