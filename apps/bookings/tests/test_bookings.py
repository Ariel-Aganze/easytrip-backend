from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.bookings import services
from apps.bookings.models import Booking, SeatOccupancy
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


@pytest.fixture
def client():
    return APIClient()


@pytest.fixture
def customer():
    return User.objects.create_user(
        phone_number="+243990000001", full_name="Traveler", password="str0ngPass!"
    )


def _published_trip(seat_mode=Vehicle.SeatSelectionMode.AUTO, with_seats=False) -> Trip:
    user = User.objects.create_user(
        phone_number="+243990000010",
        full_name="Op",
        password="str0ngPass!",
        role=User.Role.OPERATOR,
    )
    operator = Operator.objects.create(
        user=user,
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
        seat_selection_mode=seat_mode,
    )
    if with_seats:
        for i, n in enumerate(["1", "2", "3", "4"]):
            Seat.objects.create(vehicle=vehicle, number=n, row=i, column=0)
    route = Route.objects.create(
        operator=operator,
        origin=City.objects.get(name="Goma"),
        destination=City.objects.get(name="Kigali"),
    )
    return Trip.objects.create(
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


def test_create_booking_auto_assigns_seats(client, customer):
    trip = _published_trip()
    client.force_authenticate(user=customer)
    resp = client.post(
        reverse("bookings:list-create"),
        {"trip": str(trip.id), "passengers": [{"full_name": "A"}, {"full_name": "B"}]},
        format="json",
    )
    assert resp.status_code == 201
    assert resp.data["quantity"] == 2
    assert resp.data["ticket_total"] == "40.00"
    assert {p["seat_number"] for p in resp.data["passengers"]} == {"1", "2"}


def test_free_selection_and_double_hold_blocked(client, customer):
    trip = _published_trip(seat_mode=Vehicle.SeatSelectionMode.FREE, with_seats=True)
    other = User.objects.create_user(
        phone_number="+243990000002", full_name="Other", password="str0ngPass!"
    )

    client.force_authenticate(user=customer)
    first = client.post(
        reverse("bookings:list-create"),
        {"trip": str(trip.id), "passengers": [{"full_name": "A", "seat_number": "3"}]},
        format="json",
    )
    assert first.status_code == 201

    # A different customer tries the same seat -> blocked by the Redis hold
    client.force_authenticate(user=other)
    second = client.post(
        reverse("bookings:list-create"),
        {"trip": str(trip.id), "passengers": [{"full_name": "B", "seat_number": "3"}]},
        format="json",
    )
    assert second.status_code == 400


def test_confirm_marks_seat_occupied(client, customer):
    trip = _published_trip(seat_mode=Vehicle.SeatSelectionMode.FREE, with_seats=True)
    booking = services.create_booking(
        customer=customer, trip=trip, passengers=[{"full_name": "A", "seat_number": "2"}]
    )
    services.confirm_booking(booking=booking)

    booking.refresh_from_db()
    trip.refresh_from_db()
    assert booking.status == Booking.Status.CONFIRMED
    assert trip.seats_booked == 1
    assert SeatOccupancy.objects.filter(trip=trip, seat_number="2").exists()

    # Seat map now shows it occupied
    resp = client.get(reverse("bookings_public:seat-map", args=[trip.id]))
    states = {row["seat_number"]: row["state"] for row in resp.data["seats"]}
    assert states["2"] == "OCCUPIED"


def test_cancel_pending_frees_seat(customer):
    trip = _published_trip(seat_mode=Vehicle.SeatSelectionMode.FREE, with_seats=True)
    booking = services.create_booking(
        customer=customer, trip=trip, passengers=[{"full_name": "A", "seat_number": "1"}]
    )
    services.cancel_booking(booking=booking)
    booking.refresh_from_db()
    assert booking.status == Booking.Status.CANCELLED
    # Seat can be booked again
    again = services.create_booking(
        customer=customer, trip=trip, passengers=[{"full_name": "A", "seat_number": "1"}]
    )
    assert again.status == Booking.Status.PENDING


def test_booking_api_includes_trip_summary_refund_and_review_flags():
    from datetime import timedelta

    from django.utils import timezone

    from apps.geo.models import Country
    from apps.operators.models import Operator, PayoutAccount
    from apps.payments.tests.test_money_flows import _paid_booking, _trip
    from apps.refunds import services as refunds
    from apps.trips.models import Trip

    op_user = User.objects.create_user(
        phone_number="+243990000099", full_name="Op", password="str0ngPass!", role="OPERATOR"
    )
    operator = Operator.objects.create(
        user=op_user, operator_type="COMPANY", legal_name="ABC", display_name="ABC",
        country=Country.objects.get(code="CD"), status="APPROVED",
    )  # fmt: skip
    PayoutAccount.objects.create(
        operator=operator, provider="MPESA", msisdn="+243990000099", account_name="ABC",
        currency_id="USD", is_default=True,
    )  # fmt: skip
    trip = _trip(operator, "SUM-1")
    paid = _paid_booking(trip, seat="1")
    refunded = _paid_booking(trip, seat="2")
    refunds.request_refund(booking=refunded)

    client = APIClient()
    client.force_authenticate(user=paid.customer)
    row = client.get(f"/api/v1/bookings/{paid.id}/").data
    assert row["trip_label"] == "Goma → Kigali"
    assert row["operator_name"] == "ABC"
    assert row["can_review"] is False  # not departed yet
    assert row["refund_status"] is None

    Trip.objects.filter(pk=trip.pk).update(departure_datetime=timezone.now() - timedelta(hours=1))
    assert client.get(f"/api/v1/bookings/{paid.id}/").data["can_review"] is True

    client.force_authenticate(user=refunded.customer)
    row = client.get(f"/api/v1/bookings/{refunded.id}/").data
    assert row["refund_status"] == "SUCCESS"
    assert row["refund_amount"] == "20.00"
