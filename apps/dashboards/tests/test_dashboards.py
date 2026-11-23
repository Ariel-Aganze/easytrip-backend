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
from apps.operators.models import Operator, PayoutAccount
from apps.payments import services as payment_services
from apps.payments.models import Payment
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
def operator_with_sale():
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
    customer = User.objects.create_user(
        phone_number="+243990000001", full_name="T", password="str0ngPass!"
    )
    booking = booking_services.create_booking(
        customer=customer, trip=trip, passengers=[{"full_name": "A", "seat_number": "1"}]
    )
    Payment.objects.create(
        booking=booking,
        reference="PAY-DASH",
        provider="mock",
        network="MPESA",
        msisdn="+243990000001",
        amount=booking.ticket_total,
        currency_id="USD",
        status=Payment.Status.SUCCESS,
    )
    booking_services.confirm_booking(booking=booking)
    payment_services.initiate_payout(booking=booking)  # mock -> SUCCESS
    return operator


def test_operator_dashboard(client, operator_with_sale):
    client.force_authenticate(user=operator_with_sale.user)
    resp = client.get(reverse("dashboards_operator:dashboard"))
    assert resp.status_code == 200
    assert resp.data["totals"]["confirmed_bookings"] == 1
    assert resp.data["totals"]["gross_by_currency"]["USD"] == "20.00"
    assert resp.data["totals"]["net_by_currency"]["USD"] == "18.00"
    assert resp.data["payouts"]["success"]["count"] == 1


def test_operator_dashboard_requires_profile(client):
    user = User.objects.create_user(
        phone_number="+243990000055", full_name="X", password="str0ngPass!"
    )
    client.force_authenticate(user=user)
    assert client.get(reverse("dashboards_operator:dashboard")).status_code == 404


def test_admin_dashboard(client, operator_with_sale):
    admin = User.objects.create_superuser(
        phone_number="+243990000099", full_name="Admin", password="str0ngPass!"
    )
    client.force_authenticate(user=admin)
    resp = client.get(reverse("dashboards_admin:dashboard"))
    assert resp.status_code == 200
    assert resp.data["operators"]["approved"] >= 1
    assert resp.data["finance"]["platform_commission_by_currency"]["USD"] == "2.00"


def test_admin_dashboard_forbidden_for_non_admin(client, operator_with_sale):
    client.force_authenticate(user=operator_with_sale.user)
    assert client.get(reverse("dashboards_admin:dashboard")).status_code == 403


def test_operator_dashboard_shows_balance_owed(client, operator_with_sale):
    from apps.payments.models import OperatorLedgerEntry

    operator = operator_with_sale
    OperatorLedgerEntry.objects.create(
        operator=operator, currency_id="USD", kind="CLAWBACK", amount=Decimal("-7.50")
    )
    client.force_authenticate(user=operator.user)
    resp = client.get(reverse("dashboards_operator:dashboard"))
    assert resp.data["balance_owed_by_currency"] == {"USD": "7.50"}
