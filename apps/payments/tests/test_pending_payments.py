from datetime import timedelta

import pytest
from django.utils import timezone

from apps.bookings.models import Booking
from apps.payments import services as payments
from apps.payments.models import Payment, Payout
from apps.payments.providers.mock import MockProvider
from apps.payments.tests.test_money_flows import (  # noqa: F401
    _book,
    _clear_redis,
    _start_payment,
    operator,
    trip,
)
from apps.refunds.models import Refund
from apps.trips import services as trip_services

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _reset_simulation():
    MockProvider.simulated_status = {}
    yield
    MockProvider.simulated_status = {}


def _age(payment, **delta):
    Payment.objects.filter(pk=payment.pk).update(created_at=timezone.now() - timedelta(**delta))


def test_recent_payments_are_left_alone(trip):  # noqa: F811
    payment = _start_payment(_book(trip))
    MockProvider.simulated_status[payment.reference] = "SUCCESS"
    assert payments.reconcile_pending_payments()["checked"] == 0


def test_stale_payment_confirmed_by_status_query_settles_booking(trip):  # noqa: F811
    booking = _book(trip)
    payment = _start_payment(booking)
    _age(payment, minutes=20)
    MockProvider.simulated_status[payment.reference] = "SUCCESS"

    assert payments.reconcile_pending_payments()["succeeded"] == 1
    booking.refresh_from_db()
    assert booking.status == Booking.Status.CONFIRMED
    assert Payout.objects.get(booking=booking).status == Payout.Status.SUCCESS


def test_stale_payment_reported_failed(trip):  # noqa: F811
    payment = _start_payment(_book(trip))
    _age(payment, minutes=20)
    MockProvider.simulated_status[payment.reference] = "FAILED"
    assert payments.reconcile_pending_payments()["failed"] == 1
    payment.refresh_from_db()
    assert payment.status == Payment.Status.FAILED


def test_unknown_after_timeout_is_failed_but_late_webhook_still_refunds(trip):  # noqa: F811
    from apps.payments.tests.test_money_flows import _webhook

    booking = _book(trip)
    payment = _start_payment(booking)
    _age(payment, hours=25)
    assert payments.reconcile_pending_payments()["timed_out"] == 1
    payment.refresh_from_db()
    assert payment.status == Payment.Status.FAILED

    trip_services.cancel_trip(trip=trip)  # e.g. trip cancelled meanwhile
    _webhook(payment.reference)  # ...and the money finally lands
    assert Refund.objects.get(payment=payment).status == Refund.Status.SUCCESS


def test_onafriq_sends_idempotency_key(settings, monkeypatch):
    from apps.payments.providers.onafriq import OnafriqProvider

    settings.ONAFRIQ_BASE_URL, settings.ONAFRIQ_API_KEY = "https://onafriq.test", "k"
    seen = {}

    class R:
        def raise_for_status(self):
            pass

        def json(self):
            return {"id": "OQ-1", "status": "pending"}

    def fake_post(url, json, headers, timeout):
        seen.update(url=url, headers=headers, timeout=timeout)
        return R()

    monkeypatch.setattr("requests.post", fake_post)
    result = OnafriqProvider().collect(
        amount="20.00", currency="USD", msisdn="+243", network="MPESA", reference="PAY-1"
    )
    assert result.status == "PENDING"
    assert seen["headers"]["Idempotency-Key"] == "PAY-1"
    assert seen["timeout"] == (5, 30)
