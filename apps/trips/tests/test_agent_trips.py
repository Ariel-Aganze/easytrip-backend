import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from apps.geo.timezones import to_local
from apps.operators.models import AgentMembership
from apps.payments.tests.test_money_flows import (  # noqa: F401
    _clear_redis,
    _paid_booking,
    _trip,
    operator,
)
from apps.ticketing.models import Ticket

User = get_user_model()
pytestmark = pytest.mark.django_db


def test_agent_sees_todays_trips_with_boarding_counts(operator):  # noqa: F811
    trip = _trip(operator, "AG-1", hours_from_now=3)
    other_day = _trip(operator, "AG-2", hours_from_now=72)
    first = _paid_booking(trip, seat="1")
    _paid_booking(trip, seat="2")
    Ticket.objects.filter(booking=first).update(status=Ticket.Status.USED)

    agent = User.objects.create_user(
        phone_number="+243990000555", full_name="A", password="x", role="AGENT"
    )
    client = APIClient()
    client.force_authenticate(user=agent)
    day = to_local(trip.departure_datetime, "Africa/Lubumbashi").date().isoformat()

    assert client.get(f"/api/v1/agent/trips/?date={day}").data == []  # not their operator yet
    AgentMembership.objects.create(operator=operator, user=agent)
    rows = client.get(f"/api/v1/agent/trips/?date={day}").data
    assert [r["id"] for r in rows] == [str(trip.id)]
    assert rows[0]["tickets_total"] == 2 and rows[0]["tickets_boarded"] == 1
    assert rows[0]["route_label"] == "Goma → Kigali"
    assert str(other_day.id) not in {r["id"] for r in rows}

    # the manifest for that trip is open to the agent
    assert client.get(f"/api/v1/operator/trips/{trip.id}/bookings/").status_code == 200
    assert client.get("/api/v1/agent/trips/?date=bad").status_code == 400


def test_customers_cannot_list_agent_trips():
    customer = User.objects.create_user(phone_number="+243990000556", full_name="C", password="x")
    client = APIClient()
    client.force_authenticate(user=customer)
    assert client.get("/api/v1/agent/trips/").status_code == 403
