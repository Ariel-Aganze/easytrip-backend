"""Phase 1 money-correctness tests: refunds, clawbacks, payout scheduling,
unfulfilled payments and reconciliation."""

from datetime import timedelta
from decimal import Decimal
from itertools import count

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.bookings import services as booking_services
from apps.bookings.locks import is_held
from apps.bookings.models import Booking, SeatOccupancy
from apps.common.redis import get_redis
from apps.fleet.models import Seat, Vehicle, VehicleType
from apps.geo.models import City, Country
from apps.operators.models import Operator, PayoutAccount
from apps.payments import services as payments
from apps.payments.models import OperatorLedgerEntry, Payment, Payout
from apps.payments.providers import WebhookEventData
from apps.refunds import services as refunds
from apps.refunds.models import Refund
from apps.routing.models import Route
from apps.ticketing.models import Ticket
from apps.trips import services as trip_services
from apps.trips.models import Trip

User = get_user_model()
pytestmark = pytest.mark.django_db
D = Decimal
_phones = count(100)
_events = count(1)


@pytest.fixture(autouse=True)
def _clear_redis():
    get_redis().flushall()
    yield
    get_redis().flushall()


# --- builders ---------------------------------------------------------------
@pytest.fixture
def operator():
    op_user = User.objects.create_user(
        phone_number="+243990000010", full_name="Op", password="str0ngPass!", role="OPERATOR"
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
    return operator


@pytest.fixture
def trip(operator):
    return _trip(operator, registration="ABC-123")


def _trip(operator, registration, hours_from_now=48):
    vehicle = Vehicle.objects.create(
        operator=operator,
        vehicle_type=VehicleType.objects.get(code="BUS"),
        brand="Y",
        model_name="Z",
        registration_number=registration,
        capacity=4,
        seat_selection_mode=Vehicle.SeatSelectionMode.FREE,
    )
    for i, n in enumerate(["1", "2", "3", "4"]):
        Seat.objects.create(vehicle=vehicle, number=n, row=i, column=0)
    route, _ = Route.objects.get_or_create(
        operator=operator,
        origin=City.objects.get(name="Goma"),
        destination=City.objects.get(name="Kigali"),
    )
    return Trip.objects.create(
        operator=operator,
        route=route,
        vehicle=vehicle,
        departure_datetime=timezone.now() + timedelta(hours=hours_from_now),
        price=D("20.00"),
        currency_id="USD",
        total_seats=4,
        status=Trip.Status.PUBLISHED,
        published_at=timezone.now(),
    )


def _customer():
    return User.objects.create_user(
        phone_number=f"+2439900{next(_phones):05d}", full_name="Traveler", password="str0ngPass!"
    )


def _book(trip, seat="2", customer=None):
    return booking_services.create_booking(
        customer=customer or _customer(),
        trip=trip,
        passengers=[{"full_name": "Ariel", "seat_number": seat}],
    )


def _start_payment(booking) -> Payment:
    return payments.initiate_payment(booking=booking, network="MPESA", msisdn="+243990000001")


def _webhook(reference, status="SUCCESS", kind="payment"):
    return payments.process_webhook(
        provider_name="mock",
        data=WebhookEventData(
            event_id=f"evt-{next(_events)}", kind=kind, reference=reference, status=status
        ),
    )


def _paid_booking(trip, seat="2"):
    booking = _book(trip, seat)
    _webhook(_start_payment(booking).reference)
    booking.refresh_from_db()
    assert booking.status == Booking.Status.CONFIRMED
    return booking


def _debt(operator):
    return payments.outstanding_debt(operator=operator, currency_id="USD")


# --- 1.1 trip cancellation refunds everyone ---------------------------------
def test_cancelling_trip_fully_refunds_confirmed_and_cancels_pending(trip):
    paid = _paid_booking(trip, seat="1")
    pending = _book(trip, seat="3")

    trip_services.cancel_trip(trip=trip)

    paid.refresh_from_db()
    pending.refresh_from_db()
    refund = paid.refunds.get()
    assert paid.status == Booking.Status.CANCELLED
    assert refund.refund_percentage == D("100.00")
    assert refund.refund_amount == D("20.00")
    assert refund.status == Refund.Status.SUCCESS
    assert set(paid.tickets.values_list("status", flat=True)) == {Ticket.Status.CANCELLED}
    assert pending.status == Booking.Status.CANCELLED
    assert not is_held(trip.id, "3")


def test_trip_cancel_endpoint_refunds(trip, operator):
    paid = _paid_booking(trip)
    client = APIClient()
    client.force_authenticate(user=operator.user)
    resp = client.post(f"/api/v1/operator/trips/{trip.id}/cancel/")
    assert resp.status_code == 200
    assert paid.refunds.get().status == Refund.Status.SUCCESS


# --- 1.2 confirmed bookings can't skip the refund policy --------------------
def test_cancel_endpoint_refuses_paid_booking(trip):
    paid = _paid_booking(trip)
    client = APIClient()
    client.force_authenticate(user=paid.customer)
    resp = client.post(reverse("bookings:cancel", args=[paid.id]))
    assert resp.status_code == 400
    paid.refresh_from_db()
    assert paid.status == Booking.Status.CONFIRMED


def test_cancel_endpoint_still_cancels_unpaid_booking(trip):
    pending = _book(trip)
    client = APIClient()
    client.force_authenticate(user=pending.customer)
    resp = client.post(reverse("bookings:cancel", args=[pending.id]))
    assert resp.status_code == 200
    assert resp.data["status"] == "CANCELLED"


# --- 1.3 clawback ledger ----------------------------------------------------
def test_full_refund_after_payout_is_recovered_from_next_payout(trip, operator):
    first = _paid_booking(trip, seat="1")
    assert first.payout.status == Payout.Status.SUCCESS
    assert first.payout.amount == D("18.00")

    refunds.request_refund(booking=first)  # 48h before departure -> 100%
    assert _debt(operator) == D("18.00")
    clawback = OperatorLedgerEntry.objects.get(kind="CLAWBACK")
    assert clawback.amount == D("-18.00")

    second = _paid_booking(trip, seat="2")
    payout = second.payout
    assert payout.gross_amount == D("18.00")
    assert payout.deducted_amount == D("18.00")
    assert payout.amount == D("0.00")
    assert payout.status == Payout.Status.SUCCESS  # settled by offset, nothing sent
    assert _debt(operator) == D("0.00")


def test_partial_refund_debt_reduces_next_payout(trip, operator):
    first = _paid_booking(trip, seat="1")
    Trip.objects.filter(pk=trip.pk).update(departure_datetime=timezone.now() + timedelta(hours=12))
    refund = refunds.request_refund(booking=first)  # default policy tier for 12h
    clawback = refund.operator_clawback
    assert D("0") < clawback < D("18.00")

    second = _paid_booking(trip, seat="2")
    assert second.payout.deducted_amount == clawback
    assert second.payout.amount == D("18.00") - clawback
    assert _debt(operator) == D("0.00")


def test_debt_larger_than_one_payout_carries_over(operator):
    trip_a = _trip(operator, "A-1")
    trip_b = _trip(operator, "B-1")
    paid = [_paid_booking(trip_a, seat) for seat in ("1", "2")]  # 2 x 18 sent
    for booking in paid:  # then both refunded -> 36 owed
        refunds.request_refund(booking=booking)
    assert _debt(operator) == D("36.00")

    nxt = _paid_booking(trip_b, "1")
    assert nxt.payout.amount == D("0.00")
    assert _debt(operator) == D("18.00")
    last = _paid_booking(trip_b, "2")
    assert last.payout.amount == D("0.00")
    assert _debt(operator) == D("0.00")
    third = _paid_booking(trip_b, "3")
    assert third.payout.amount == D("18.00")


def test_refund_while_payout_in_flight_then_failed_is_not_charged_twice(
    trip, operator, monkeypatch
):
    from apps.payments.providers.base import ProviderResult
    from apps.payments.providers.mock import MockProvider

    monkeypatch.setattr(
        MockProvider,
        "payout",
        lambda self, **kw: ProviderResult(provider_reference="P", status="PENDING"),
    )
    booking = _paid_booking(trip)
    assert booking.payout.status == Payout.Status.PROCESSING

    refunds.request_refund(booking=booking)  # money considered sent -> clawback
    assert _debt(operator) == D("18.00")

    _webhook(booking.payout.reference, status="FAILED", kind="payout")
    monkeypatch.undo()
    payout = payments.initiate_payout(booking=booking)
    # Booking was fully refunded: nothing owed, and the clawback is dropped.
    assert payout.status == Payout.Status.CANCELLED
    assert _debt(operator) == D("0.00")


# --- 1.4 payout release after departure -------------------------------------
def test_after_departure_mode_holds_payout_until_due(trip, settings):
    settings.PAYOUT_RELEASE_MODE = "AFTER_DEPARTURE"
    settings.PAYOUT_RELEASE_DELAY_HOURS = 2
    booking = _paid_booking(trip)
    payout = booking.payout
    assert payout.status == Payout.Status.PENDING
    assert payout.release_after == trip.departure_datetime + timedelta(hours=2)

    payments.reconcile_payouts()
    payout.refresh_from_db()
    assert payout.status == Payout.Status.PENDING  # not due yet

    Payout.objects.filter(pk=payout.pk).update(release_after=timezone.now() - timedelta(minutes=1))
    payments.reconcile_payouts()
    payout.refresh_from_db()
    assert payout.status == Payout.Status.SUCCESS
    assert payout.amount == D("18.00")


def test_refund_before_release_pays_reduced_amount_without_ledger(trip, settings):
    settings.PAYOUT_RELEASE_MODE = "AFTER_DEPARTURE"
    booking = _paid_booking(trip)
    Trip.objects.filter(pk=trip.pk).update(departure_datetime=timezone.now() + timedelta(hours=12))
    refund = refunds.request_refund(booking=booking)
    assert not OperatorLedgerEntry.objects.exists()

    Payout.objects.filter(booking=booking).update(release_after=timezone.now())
    payments.reconcile_payouts()
    payout = Payout.objects.get(booking=booking)
    assert payout.status == Payout.Status.SUCCESS
    assert payout.amount == D("18.00") - refund.operator_clawback


def test_full_refund_before_release_cancels_payout(trip, settings):
    settings.PAYOUT_RELEASE_MODE = "AFTER_DEPARTURE"
    booking = _paid_booking(trip)
    refunds.request_refund(booking=booking)
    Payout.objects.filter(booking=booking).update(release_after=timezone.now())
    payments.reconcile_payouts()
    assert Payout.objects.get(booking=booking).status == Payout.Status.CANCELLED


# --- 1.5 paid but no seat -> automatic refund + admin alert -----------------
def test_paid_after_seat_taken_is_refunded_and_admins_alerted(trip, settings):
    settings.ADMINS = [("Ops", "ops@example.com")]
    booking = _book(trip, seat="2")
    payment = _start_payment(booking)
    other = _book(trip, seat="1")  # simulate the race: another booking holds seat 2's occupancy
    SeatOccupancy.objects.create(trip=trip, seat_number="2", booking=other)

    _webhook(payment.reference)

    payment.refresh_from_db()
    booking.refresh_from_db()
    refund = Refund.objects.get(payment=payment)
    assert payment.status == Payment.Status.SUCCESS
    assert booking.status == Booking.Status.PENDING
    assert refund.kind == Refund.Kind.UNFULFILLED_PAYMENT
    assert refund.refund_amount == D("20.00")
    assert refund.operator_clawback == D("0.00")
    assert refund.status == Refund.Status.SUCCESS
    assert not Payout.objects.filter(booking=booking).exists()
    assert len(mail.outbox) == 1 and refund.reference in mail.outbox[0].subject


def test_payment_landing_after_expiry_revives_booking_if_seat_free(trip):
    booking = _book(trip, seat="2")
    payment = _start_payment(booking)
    get_redis().flushall()  # hold TTL elapsed
    booking_services.expire_booking(booking=booking)

    _webhook(payment.reference)

    booking.refresh_from_db()
    assert booking.status == Booking.Status.CONFIRMED
    assert booking.tickets.count() == 1
    assert not Refund.objects.exists()


def test_payment_landing_after_expiry_refunds_if_seat_rebooked(trip):
    booking = _book(trip, seat="2")
    payment = _start_payment(booking)
    get_redis().flushall()
    booking_services.expire_booking(booking=booking)
    _book(trip, seat="2")  # someone else now holds seat 2

    _webhook(payment.reference)

    booking.refresh_from_db()
    assert booking.status == Booking.Status.EXPIRED
    assert Refund.objects.get(payment=payment).kind == Refund.Kind.UNFULFILLED_PAYMENT


def test_payment_for_cancelled_booking_is_refunded(trip):
    booking = _book(trip)
    payment = _start_payment(booking)
    trip_services.cancel_trip(trip=trip)

    _webhook(payment.reference)

    assert Refund.objects.get(payment=payment).status == Refund.Status.SUCCESS
    assert not Payout.objects.filter(booking=booking).exists()


def test_duplicate_payment_is_refunded(trip):
    booking = _book(trip)
    first = _start_payment(booking)
    second = _start_payment(booking)  # e.g. customer retried before the first landed
    _webhook(first.reference)
    _webhook(second.reference)

    assert Refund.objects.get(payment=second).kind == Refund.Kind.UNFULFILLED_PAYMENT
    assert not Refund.objects.filter(payment=first).exists()
    assert Payout.objects.get(booking=booking).amount == D("18.00")


def test_unfulfilled_refund_is_idempotent_on_webhook_retry(trip):
    booking = _book(trip)
    payment = _start_payment(booking)
    trip_services.cancel_trip(trip=trip)
    _webhook(payment.reference)
    Payment.objects.filter(pk=payment.pk).update(status=Payment.Status.PENDING)
    _webhook(payment.reference)  # new event id, same payment
    assert Refund.objects.filter(payment=payment).count() == 1


# --- 1.6 / 1.7 payout reliability & reconciliation --------------------------
def test_payout_row_exists_even_if_enqueue_is_lost(trip, monkeypatch):
    monkeypatch.setattr(payments, "_enqueue_payout", lambda booking: None)  # broker down
    booking = _paid_booking(trip)
    payout = Payout.objects.get(booking=booking)
    assert payout.status == Payout.Status.PENDING

    payments.reconcile_payouts()  # not stale yet
    payout.refresh_from_db()
    assert payout.status == Payout.Status.PENDING

    Payout.objects.filter(pk=payout.pk).update(updated_at=timezone.now() - timedelta(hours=1))
    payments.reconcile_payouts()
    payout.refresh_from_db()
    assert payout.status == Payout.Status.SUCCESS


def test_enqueue_swallows_broker_errors(settings):
    from django.db import transaction

    from apps.common.tasks import enqueue

    settings.CELERY_TASK_ALWAYS_EAGER = False

    class Boom:
        name = "boom"

        def delay(self, *a, **k):
            raise ConnectionError("broker down")

    with transaction.atomic():
        enqueue(Boom(), "x")
    # Test DB transactions never commit, so run the on_commit callback directly.
    for _sid, callback, _robust in transaction.get_connection().run_on_commit:
        callback()  # must not raise


def test_reconcile_creates_missing_payout(trip):
    booking = _paid_booking(trip)
    Payout.objects.filter(booking=booking).delete()
    result = payments.reconcile_payouts()
    assert result["created"] == 1
    assert Payout.objects.get(booking=booking).status == Payout.Status.SUCCESS


def test_reconcile_retries_failed_payouts_up_to_max(trip, settings):
    settings.PAYOUT_MAX_ATTEMPTS = 3
    booking = _paid_booking(trip)
    Payout.objects.filter(booking=booking).update(status=Payout.Status.FAILED, attempts=3)
    payments.reconcile_payouts()
    assert Payout.objects.get(booking=booking).status == Payout.Status.FAILED  # gave up
    Payout.objects.filter(booking=booking).update(attempts=1)
    payments.reconcile_payouts()
    assert Payout.objects.get(booking=booking).status == Payout.Status.SUCCESS


def test_no_payout_without_successful_payment(trip):
    booking = _book(trip)
    booking_services.confirm_booking(booking=booking)  # confirmed but never paid
    payout = payments.initiate_payout(booking=booking)
    assert payout.status == Payout.Status.CANCELLED


# --- 1.8 trip completion and no-shows ---------------------------------------
def test_finished_trips_complete_and_unscanned_tickets_become_no_show(trip, operator, settings):
    settings.TRIP_COMPLETE_GRACE_HOURS = 6
    boarded = _paid_booking(trip, seat="1")
    absent = _paid_booking(trip, seat="2")
    ticket = boarded.tickets.get()
    ticket.status = Ticket.Status.USED
    ticket.save()

    assert trip_services.complete_finished_trips() == 0  # still in the future

    Trip.objects.filter(pk=trip.pk).update(
        departure_datetime=timezone.now() - timedelta(hours=12),
        arrival_datetime=timezone.now() - timedelta(hours=8),
    )
    assert trip_services.complete_finished_trips() == 1
    trip.refresh_from_db()
    assert trip.status == Trip.Status.COMPLETED
    assert boarded.tickets.get().status == Ticket.Status.USED
    assert absent.tickets.get().status == Ticket.Status.NO_SHOW


def test_trip_within_grace_period_is_not_completed(trip, settings):
    settings.TRIP_COMPLETE_GRACE_HOURS = 6
    Trip.objects.filter(pk=trip.pk).update(
        departure_datetime=timezone.now() - timedelta(hours=8),
        arrival_datetime=timezone.now() - timedelta(hours=2),
    )
    assert trip_services.complete_finished_trips() == 0
