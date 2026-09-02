# 📄 apps/ratings/tests/test_ratings.py   → NEW FILE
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
from apps.ratings.models import OperatorRating, Review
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


def _departed_booking():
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
        departure_datetime=timezone.now() + timedelta(days=1),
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
    trip.departure_datetime = timezone.now() - timedelta(hours=1)  # now it has departed
    trip.save(update_fields=["departure_datetime"])
    return customer, operator, booking


def test_review_after_departure_updates_aggregate(client):
    customer, operator, booking = _departed_booking()
    client.force_authenticate(user=customer)
    resp = client.post(
        reverse("ratings:list-create"),
        {"booking": str(booking.id), "overall_rating": 5, "comment": "Great"},
        format="json",
    )
    assert resp.status_code == 201
    rating = OperatorRating.objects.get(operator=operator)
    assert rating.count == 1
    assert rating.average == Decimal("5.00")


def test_cannot_review_before_departure(client):
    customer, operator, booking = _departed_booking()
    booking.trip.departure_datetime = timezone.now() + timedelta(days=2)  # move back to the future
    booking.trip.save(update_fields=["departure_datetime"])
    client.force_authenticate(user=customer)
    resp = client.post(
        reverse("ratings:list-create"),
        {"booking": str(booking.id), "overall_rating": 4},
        format="json",
    )
    assert resp.status_code == 400


def test_duplicate_review_rejected(client):
    customer, operator, booking = _departed_booking()
    Review.objects.create(
        booking=booking, customer=customer, operator=operator, trip=booking.trip, overall_rating=4
    )
    client.force_authenticate(user=customer)
    resp = client.post(
        reverse("ratings:list-create"),
        {"booking": str(booking.id), "overall_rating": 5},
        format="json",
    )
    assert resp.status_code == 400


def test_public_operator_reviews_summary(client):
    customer, operator, booking = _departed_booking()
    Review.objects.create(
        booking=booking, customer=customer, operator=operator, trip=booking.trip, overall_rating=4
    )
    resp = client.get(reverse("ratings_public:operator-reviews", args=[operator.id]))
    assert resp.status_code == 200
    assert resp.data["summary"]["count"] == 1
    assert resp.data["summary"]["average"] == "4.00"
