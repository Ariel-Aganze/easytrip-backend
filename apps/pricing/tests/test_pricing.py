from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.fleet.models import Vehicle, VehicleType
from apps.geo.models import City, Country
from apps.operators.models import Operator
from apps.pricing import services
from apps.pricing.models import CommissionRule
from apps.routing.models import Route
from apps.trips.models import Trip

User = get_user_model()
pytestmark = pytest.mark.django_db


@pytest.fixture
def trip():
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
        capacity=49,
    )
    route = Route.objects.create(
        operator=operator,
        origin=City.objects.get(name="Goma"),
        destination=City.objects.get(name="Kigali"),
    )
    return Trip.objects.create(
        operator=operator,
        route=route,
        vehicle=vehicle,
        departure_datetime=timezone.now() + timedelta(days=3),
        price=Decimal("20.00"),
        currency_id="USD",
        total_seats=49,
    )


def test_resolves_seeded_global_default(trip):
    assert services.resolve_commission_percentage(trip=trip) == Decimal("10.00")


def test_operator_rule_overrides_global(trip):
    CommissionRule.objects.create(
        scope_type="OPERATOR", operator=trip.operator, percentage=Decimal("7.50")
    )
    assert services.resolve_commission_percentage(trip=trip) == Decimal("7.50")


def test_route_rule_has_highest_precedence(trip):
    CommissionRule.objects.create(
        scope_type="OPERATOR", operator=trip.operator, percentage=Decimal("7.50")
    )
    CommissionRule.objects.create(scope_type="ROUTE", route=trip.route, percentage=Decimal("5.00"))
    assert services.resolve_commission_percentage(trip=trip) == Decimal("5.00")


def test_quote_splits_usd_fare(trip):
    quote = services.quote_trip(trip=trip, quantity=1)
    assert quote["commission_amount"] == Decimal("2.00")
    assert quote["operator_amount"] == Decimal("18.00")
    assert quote["commission_amount"] + quote["operator_amount"] == quote["ticket_total"]


def test_quote_rounds_zero_decimal_currency(trip):
    trip.currency_id = "RWF"  # 0 decimal places
    trip.price = Decimal("1000")
    trip.save()
    quote = services.quote_trip(trip=trip, quantity=1)
    assert quote["commission_amount"] == Decimal("100")
    assert quote["operator_amount"] == Decimal("900")


def test_admin_creates_rule_and_non_admin_forbidden(trip):
    client = APIClient()
    payload = {"scope_type": "COUNTRY", "country": "CD", "percentage": "8.00"}

    # non-admin
    client.force_authenticate(user=trip.operator.user)
    assert (
        client.post(
            reverse("pricing_admin:commission-rule-list"), payload, format="json"
        ).status_code
        == 403
    )

    # admin
    admin = User.objects.create_superuser(
        phone_number="+243990000099", full_name="Admin", password="str0ngPass!"
    )
    client.force_authenticate(user=admin)
    resp = client.post(reverse("pricing_admin:commission-rule-list"), payload, format="json")
    assert resp.status_code == 201


def test_global_rule_cannot_target(trip):
    admin = User.objects.create_superuser(
        phone_number="+243990000098", full_name="Admin", password="str0ngPass!"
    )
    client = APIClient()
    client.force_authenticate(user=admin)
    resp = client.post(
        reverse("pricing_admin:commission-rule-list"),
        {"scope_type": "GLOBAL", "operator": str(trip.operator.id), "percentage": "9.00"},
        format="json",
    )
    assert resp.status_code == 400
