"""Phase 2: the operator-portal endpoints the web app calls
(bookings, trip bookings, payouts, earnings, reviews, rating summary)."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from apps.geo.models import Country
from apps.operators.models import AgentMembership, Operator
from apps.payments.models import OperatorLedgerEntry
from apps.payments.tests.test_money_flows import (  # noqa: F401  (fixtures)
    _book,
    _clear_redis,
    _customer,
    _paid_booking,
    _trip,
    operator,
    trip,
)
from apps.ratings.models import Review
from apps.refunds import services as refunds
from apps.trips.models import Trip

User = get_user_model()
pytestmark = pytest.mark.django_db
D = Decimal


def _client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def _results(resp):
    return resp.data["results"] if isinstance(resp.data, dict) else resp.data


@pytest.fixture
def other_operator():
    user = User.objects.create_user(
        phone_number="+243990000020", full_name="Other", password="str0ngPass!", role="OPERATOR"
    )
    return Operator.objects.create(
        user=user,
        operator_type=Operator.Type.COMPANY,
        legal_name="XYZ",
        display_name="XYZ",
        country=Country.objects.get(code="CD"),
        status=Operator.Status.APPROVED,
    )


# --- 2.1 GET /operator/bookings/ --------------------------------------------
def test_bookings_list_shape_and_scoping(operator, trip, other_operator):  # noqa: F811
    paid = _paid_booking(trip, seat="1")
    _paid_booking(_trip(other_operator, "XYZ-1"), seat="1")  # not ours

    resp = _client(operator.user).get("/api/v1/operator/bookings/")
    assert resp.status_code == 200
    rows = _results(resp)
    assert [r["reference"] for r in rows] == [paid.reference]
    row = rows[0]
    assert row["passenger_name"] == "Ariel"
    assert row["seat_number"] == "1"
    assert row["amount"] == "20.00"
    assert row["currency"] == "USD"
    assert row["status"] == "CONFIRMED"
    assert row["payment_status"] == "SUCCESS"
    assert row["ticket_number"].startswith("TKT-")
    assert row["trip_label"] == "Goma → Kigali"
    assert row["passengers"][0]["ticket_status"] == "VALID"


def test_bookings_filters(operator, trip):  # noqa: F811
    paid = _paid_booking(trip, seat="1")
    pending = _book(trip, seat="2")
    other_trip = _trip(operator, "ABC-999")
    elsewhere = _paid_booking(other_trip, seat="1")
    client = _client(operator.user)

    def refs(qs):
        return {r["reference"] for r in _results(client.get(f"/api/v1/operator/bookings/{qs}"))}

    assert refs("?status=PENDING") == {pending.reference}
    assert refs(f"?trip={other_trip.id}") == {elsewhere.reference}
    assert refs(f"?q={paid.reference[-3:]}") >= {paid.reference}
    assert client.get("/api/v1/operator/bookings/?status=NOPE").status_code == 400


def test_payment_status_reflects_refunds_and_pending(operator, trip):  # noqa: F811
    refunded = _paid_booking(trip, seat="1")
    refunds.request_refund(booking=refunded)
    pending = _book(trip, seat="2")
    rows = {
        r["reference"]: r
        for r in _results(_client(operator.user).get("/api/v1/operator/bookings/"))
    }
    assert rows[refunded.reference]["payment_status"] == "REFUNDED"
    assert rows[refunded.reference]["status"] == "CANCELLED"
    assert rows[pending.reference]["payment_status"] == "PENDING"


def test_bookings_list_has_no_n_plus_one(operator, trip, django_assert_max_num_queries):  # noqa: F811
    for seat in ("1", "2", "3", "4"):
        _paid_booking(trip, seat=seat)
    with django_assert_max_num_queries(12):
        resp = _client(operator.user).get("/api/v1/operator/bookings/")
    assert len(_results(resp)) == 4


def test_operator_endpoints_require_operator_role_and_profile():
    customer = _customer()
    assert _client(customer).get("/api/v1/operator/bookings/").status_code == 403
    no_profile = User.objects.create_user(
        phone_number="+243990000030", full_name="New Op", password="str0ngPass!", role="OPERATOR"
    )
    for path in ("bookings", "payouts", "earnings", "reviews", "rating-summary"):
        assert _client(no_profile).get(f"/api/v1/operator/{path}/").status_code == 404


# --- 2.2 GET /operator/trips/{id}/bookings/ ---------------------------------
def test_trip_bookings_for_operator_and_agent(operator, trip, other_operator):  # noqa: F811
    paid = _paid_booking(trip, seat="1")
    url = f"/api/v1/operator/trips/{trip.id}/bookings/"

    resp = _client(operator.user).get(url)
    assert resp.status_code == 200
    assert isinstance(resp.data, list)  # unpaginated manifest
    assert [r["reference"] for r in resp.data] == [paid.reference]

    agent = User.objects.create_user(
        phone_number="+243990000040", full_name="Agent", password="str0ngPass!", role="AGENT"
    )
    assert _client(agent).get(url).status_code == 403
    AgentMembership.objects.create(operator=operator, user=agent)
    assert _client(agent).get(url).status_code == 200

    assert _client(other_operator.user).get(url).status_code == 403


# --- 2.3 GET /operator/payouts/ ---------------------------------------------
def test_payouts_list(operator, trip):  # noqa: F811
    paid = _paid_booking(trip, seat="1")
    client = _client(operator.user)
    rows = _results(client.get("/api/v1/operator/payouts/"))
    assert len(rows) == 1
    row = rows[0]
    assert row["booking_reference"] == paid.reference
    assert row["gross"] == "20.00"
    assert row["commission"] == "2.00"
    assert row["entitlement"] == "18.00"
    assert row["amount"] == "18.00"
    assert row["status"] == "SUCCESS"
    assert row["destination"] == "M-Pesa •••• 0010"
    assert row["paid_at"] is not None

    assert _results(client.get("/api/v1/operator/payouts/?status=FAILED")) == []
    assert client.get("/api/v1/operator/payouts/?status=PAID").status_code == 400


# --- 2.4 GET /operator/earnings/ --------------------------------------------
def test_earnings_roll_up(operator, trip):  # noqa: F811
    _paid_booking(trip, seat="1")
    refunded = _paid_booking(trip, seat="2")
    refunds.request_refund(booking=refunded)  # 100% after payout -> 18 owed

    resp = _client(operator.user).get("/api/v1/operator/earnings/")
    assert resp.status_code == 200
    assert resp.data == [
        {
            "currency": "USD",
            "gross": "20.00",  # only the still-confirmed booking
            "commission": "2.00",
            "net": "18.00",
            "paid_out": "36.00",  # both payouts were sent before the refund
            "pending": "0.00",
            "balance_owed": "18.00",
        }
    ]
    assert OperatorLedgerEntry.objects.filter(operator=operator).count() == 1


def test_earnings_empty_for_new_operator(operator):  # noqa: F811
    assert _client(operator.user).get("/api/v1/operator/earnings/").data == []


# --- 2.5 reviews + rating summary -------------------------------------------
def _review(booking, overall, punctuality=None, service=None, published=True):
    Trip.objects.filter(pk=booking.trip_id).update(
        departure_datetime=timezone.now() - timedelta(hours=1)
    )
    return Review.objects.create(
        booking=booking,
        customer=booking.customer,
        operator=booking.trip.operator,
        trip=booking.trip,
        overall_rating=overall,
        punctuality_rating=punctuality,
        service_rating=service,
        comment="ok",
        is_published=published,
    )


def test_reviews_and_summary(operator, trip, other_operator):  # noqa: F811
    b1, b2, b3 = (_paid_booking(trip, seat=s) for s in ("1", "2", "3"))
    b1.customer.full_name = "Ariel Aganze Kulimushi"
    b1.customer.save()
    _review(b1, 5, punctuality=4, service=5)
    _review(b2, 4, punctuality=2)
    _review(b3, 1, published=False)  # hidden by moderation
    _review(_paid_booking(_trip(other_operator, "XYZ-2"), seat="1"), 1)  # not ours

    client = _client(operator.user)
    rows = _results(client.get("/api/v1/operator/reviews/"))
    assert sorted(r["rating"] for r in rows) == [4, 5]
    five = next(r for r in rows if r["rating"] == 5)
    assert five["passenger_name"] == "Ariel K."
    assert five["trip_label"] == "Goma → Kigali"
    assert [r["rating"] for r in _results(client.get("/api/v1/operator/reviews/?rating=4"))] == [4]
    assert client.get("/api/v1/operator/reviews/?rating=9").status_code == 400

    summary = client.get("/api/v1/operator/rating-summary/").data
    assert summary == {
        "average": "4.50",
        "count": 2,
        "punctuality": "3.00",
        "service": "5.00",
        "vehicle": None,
        "distribution": {"5": 1, "4": 1, "3": 0, "2": 0, "1": 0},
    }


def test_rating_summary_with_no_reviews(operator):  # noqa: F811
    summary = _client(operator.user).get("/api/v1/operator/rating-summary/").data
    assert summary["average"] == "0.00"
    assert summary["count"] == 0
    assert summary["punctuality"] is None
