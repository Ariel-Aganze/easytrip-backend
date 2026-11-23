from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from rest_framework.test import APIClient

from apps.bookings.models import Booking
from apps.payments.models import Payment, Payout

from .test_payments import _clear_redis, _initiate, booking, customer  # noqa: F401

pytestmark = pytest.mark.django_db


def _pending_payment(customer, booking):  # noqa: F811
    resp = _initiate(APIClient(), customer, booking)
    assert resp.status_code == 201
    return Payment.objects.get(pk=resp.data["id"])


def test_success_by_booking_reference_confirms_and_pays_out(customer, booking):  # noqa: F811
    payment = _pending_payment(customer, booking)
    out = StringIO()
    call_command("simulate_payment", booking.reference.lower(), stdout=out)

    payment.refresh_from_db()
    booking.refresh_from_db()
    assert payment.status == Payment.Status.SUCCESS
    assert booking.status == Booking.Status.CONFIRMED
    assert booking.tickets.count() == 1
    assert Payout.objects.get(booking=booking).status == Payout.Status.SUCCESS
    assert "CONFIRMED" in out.getvalue()


def test_failed_by_payment_reference(customer, booking):  # noqa: F811
    payment = _pending_payment(customer, booking)
    call_command("simulate_payment", payment.reference, "--status", "FAILED", stdout=StringIO())

    payment.refresh_from_db()
    booking.refresh_from_db()
    assert payment.status == Payment.Status.FAILED
    assert booking.status == Booking.Status.PENDING


def test_already_paid_is_rejected(customer, booking):  # noqa: F811
    payment = _pending_payment(customer, booking)
    call_command("simulate_payment", payment.reference, stdout=StringIO())
    with pytest.raises(CommandError, match="already SUCCESS"):
        call_command("simulate_payment", payment.reference, stdout=StringIO())


def test_unknown_reference(customer, booking):  # noqa: F811
    with pytest.raises(CommandError, match="No payment found"):
        call_command("simulate_payment", booking.reference, stdout=StringIO())


def test_refuses_real_provider(settings, customer, booking):  # noqa: F811
    settings.PAYMENT_PROVIDER = "onafriq"
    with pytest.raises(CommandError, match="mock provider only"):
        call_command("simulate_payment", booking.reference, stdout=StringIO())
