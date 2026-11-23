from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.payments.tests.test_money_flows import (  # noqa: F401
    _clear_redis,
    _paid_booking,
    operator,
    trip,
)
from apps.refunds import services
from apps.trips.models import Trip

pytestmark = pytest.mark.django_db
URL = "/api/v1/operator/cancellation-policy/"


@pytest.fixture
def api(operator):  # noqa: F811
    client = APIClient()
    client.force_authenticate(user=operator.user)
    return client


def test_defaults_to_platform_policy(api):
    data = api.get(URL).data
    assert data["is_default"] is True
    assert data["tiers"]  # seeded platform policy


def test_operator_policy_applies_to_refunds_and_can_be_reset(api, trip):  # noqa: F811
    resp = api.put(
        URL,
        {
            "name": "Strict",
            "tiers": [
                {"min_hours_before": 0, "refund_percentage": "0"},
                {"min_hours_before": 72, "refund_percentage": "50"},
            ],
        },
        format="json",
    )
    assert resp.status_code == 200, resp.data
    assert resp.data["is_default"] is False
    assert [t["min_hours_before"] for t in resp.data["tiers"]] == [72, 0]  # sorted

    booking = _paid_booking(trip)  # departs in 48h -> 0% under "Strict"
    assert services.compute_refund(booking=booking)["refund_percentage"] == Decimal("0.00")
    Trip.objects.filter(pk=trip.pk).update(departure_datetime=timezone.now() + timedelta(days=5))
    booking.refresh_from_db()
    assert services.compute_refund(booking=booking)["refund_percentage"] == Decimal("50.00")

    assert api.delete(URL).status_code == 204
    assert api.get(URL).data["is_default"] is True


@pytest.mark.parametrize(
    "tiers",
    [
        [],
        [{"min_hours_before": 24, "refund_percentage": "50"}] * 2,
        [
            {"min_hours_before": 48, "refund_percentage": "50"},
            {"min_hours_before": 2, "refund_percentage": "80"},  # later refunds more
        ],
        [{"min_hours_before": 1, "refund_percentage": "120"}],
    ],
)
def test_invalid_policies_rejected(api, tiers):
    assert api.put(URL, {"name": "x", "tiers": tiers}, format="json").status_code == 400
