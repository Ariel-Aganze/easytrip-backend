"""Phase 3 admin APIs: users, vehicles, trips, documents, finance, audit log."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.audit.models import AuditLog
from apps.bookings.models import Booking
from apps.fleet.models import Vehicle
from apps.operators.models import OperatorDocument
from apps.payments import services as payments
from apps.payments.models import Payment, Payout
from apps.payments.reconciliation import reconciliation_report
from apps.payments.tests.test_money_flows import (  # noqa: F401  (fixtures)
    _book,
    _clear_redis,
    _paid_booking,
    _start_payment,
    _trip,
    _webhook,
    operator,
    trip,
)
from apps.refunds import services as refunds
from apps.refunds.models import Refund
from apps.trips import services as trip_services
from apps.trips.models import Trip

User = get_user_model()
pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def admin():
    return User.objects.create_user(
        phone_number="+243990009999", full_name="Admin", password="str0ngPass!", role="ADMIN"
    )


@pytest.fixture
def api(admin):
    client = APIClient()
    client.force_authenticate(user=admin)
    return client


def _rows(resp):
    assert resp.status_code == 200, resp.data
    return resp.data["results"] if isinstance(resp.data, dict) else resp.data


def test_admin_endpoints_reject_non_admins(operator):  # noqa: F811
    client = APIClient()
    client.force_authenticate(user=operator.user)
    for path in (
        "users/",
        "vehicles/",
        "trips/",
        "payments/",
        "payouts/",
        "ledger/",
        "reconciliation/",
        "audit-log/",
    ):
        assert client.get(f"/api/v1/admin/{path}").status_code == 403, path


# --- 3.3 users --------------------------------------------------------------
def test_create_agent_without_password_and_list(api):
    resp = api.post(
        "/api/v1/admin/users/",
        {"phone_number": "+250780000001", "full_name": "Gate Agent", "role": "AGENT"},
        format="json",
    )
    assert resp.status_code == 201, resp.data
    assert resp.data["has_usable_password"] is False  # sets one via password reset
    assert [u["full_name"] for u in _rows(api.get("/api/v1/admin/users/?role=AGENT"))] == [
        "Gate Agent"
    ]
    assert _rows(api.get("/api/v1/admin/users/?q=0780000001"))[0]["role"] == "AGENT"
    assert AuditLog.objects.filter(action="user.create").exists()


def test_public_roles_cannot_be_created_by_admin_endpoint(api):
    resp = api.post(
        "/api/v1/admin/users/",
        {"phone_number": "+250780000002", "full_name": "X", "role": "CUSTOMER"},
        format="json",
    )
    assert resp.status_code == 400


def test_suspend_user_revokes_tokens_and_blocks_self_suspend(api, admin):
    user = User.objects.create_user(
        phone_number="+243990000123", full_name="Bad", password="str0ngPass!"
    )
    refresh = RefreshToken.for_user(user)

    resp = api.post(f"/api/v1/admin/users/{user.id}/suspend/", {"reason": "fraud"})
    assert resp.status_code == 200 and resp.data["is_active"] is False
    refresh_resp = APIClient().post("/api/v1/auth/token/refresh/", {"refresh": str(refresh)})
    assert refresh_resp.status_code == 401
    assert AuditLog.objects.get(action="user.suspend").data["reason"] == "fraud"

    assert api.post(f"/api/v1/admin/users/{admin.id}/suspend/").status_code == 400
    assert api.post(f"/api/v1/admin/users/{user.id}/activate/").data["is_active"] is True


# --- 3.4 vehicles -----------------------------------------------------------
def test_vehicle_verification_queue_and_suspension(api, trip, settings):  # noqa: F811
    vehicle = trip.vehicle
    assert [v["id"] for v in _rows(api.get("/api/v1/admin/vehicles/?is_verified=false"))] == [
        str(vehicle.id)
    ]
    assert api.post(f"/api/v1/admin/vehicles/{vehicle.id}/verify/").data["is_verified"] is True
    assert _rows(api.get("/api/v1/admin/vehicles/?is_verified=false")) == []

    resp = api.post(f"/api/v1/admin/vehicles/{vehicle.id}/suspend/", {"note": "brakes"})
    assert resp.data["status"] == "SUSPENDED"
    # The operator cannot lift an admin suspension...
    op_client = APIClient()
    op_client.force_authenticate(user=trip.operator.user)
    resp = op_client.patch(
        f"/api/v1/fleet/vehicles/{vehicle.id}/", {"status": "ACTIVE"}, format="json"
    )
    assert resp.status_code == 400
    # ...and can't publish with it.
    draft = Trip.objects.create(
        operator=trip.operator,
        route=trip.route,
        vehicle=vehicle,
        departure_datetime=timezone.now() + timedelta(days=3),
        price=D("20.00"),
        currency_id="USD",
    )
    assert op_client.post(f"/api/v1/operator/trips/{draft.id}/publish/").status_code == 400

    assert api.post(f"/api/v1/admin/vehicles/{vehicle.id}/reinstate/").data["status"] == "ACTIVE"
    actions = set(AuditLog.objects.values_list("action", flat=True))
    assert {"vehicle.verify", "vehicle.suspend", "vehicle.reinstate"} <= actions


def test_publishing_requires_verified_vehicle_when_enabled(trip, settings):  # noqa: F811
    from apps.common.exceptions import ApplicationError

    settings.REQUIRE_VEHICLE_VERIFICATION = True
    draft = Trip.objects.create(
        operator=trip.operator,
        route=trip.route,
        vehicle=trip.vehicle,
        departure_datetime=timezone.now() + timedelta(days=3),
        price=D("20.00"),
        currency_id="USD",
    )
    with pytest.raises(ApplicationError, match="verified"):
        trip_services.publish_trip(trip=draft)
    Vehicle.objects.filter(pk=trip.vehicle_id).update(is_verified=True)
    draft.refresh_from_db()
    assert trip_services.publish_trip(trip=draft).status == Trip.Status.PUBLISHED


# --- 3.5 trips --------------------------------------------------------------
def test_admin_trip_list_filters_and_cancel_refunds(api, trip):  # noqa: F811
    paid = _paid_booking(trip)
    day = trip.departure_datetime.date().isoformat()
    assert len(_rows(api.get(f"/api/v1/admin/trips/?status=PUBLISHED&date_from={day}"))) == 1
    assert _rows(api.get("/api/v1/admin/trips/?date_to=2000-01-01")) == []

    assert api.post(f"/api/v1/admin/trips/{trip.id}/cancel/", {}).status_code == 400  # reason
    resp = api.post(f"/api/v1/admin/trips/{trip.id}/cancel/", {"reason": "road closed"})
    assert resp.status_code == 200 and resp.data["status"] == "CANCELLED"
    refund = paid.refunds.get()
    assert refund.refund_amount == D("20.00")
    assert "road closed" in refund.reason
    entry = AuditLog.objects.get(action="trip.cancel")
    assert entry.actor.role == "ADMIN"


# --- 3.7 documents ----------------------------------------------------------
def test_document_review(api, operator):  # noqa: F811
    doc = OperatorDocument.objects.create(
        operator=operator,
        document_type="INSURANCE",
        file=SimpleUploadedFile("ins.pdf", b"%PDF-1.4"),
    )
    base = f"/api/v1/admin/operators/{operator.id}/documents/{doc.id}"
    assert api.post(f"{base}/reject/", {}).status_code == 400  # note required
    resp = api.post(f"{base}/reject/", {"note": "Expired, upload the 2026 one"})
    assert resp.data["status"] == "REJECTED"
    assert resp.data["note"] == "Expired, upload the 2026 one"
    assert api.post(f"{base}/approve/").data["status"] == "APPROVED"
    assert AuditLog.objects.filter(action__startswith="document.").count() == 2


# --- 3.6 finance ------------------------------------------------------------
def test_payment_payout_ledger_lists(api, trip):  # noqa: F811
    paid = _paid_booking(trip, seat="1")
    refunds.request_refund(booking=paid)
    assert _rows(api.get(f"/api/v1/admin/payments/?q={paid.reference}"))[0]["status"] == "SUCCESS"
    payout = _rows(api.get("/api/v1/admin/payouts/?status=SUCCESS"))[0]
    assert payout["operator_name"] == "ABC"
    ledger = _rows(api.get("/api/v1/admin/ledger/?kind=CLAWBACK"))
    assert ledger[0]["amount"] == "-18.00"
    assert ledger[0]["refund_reference"].startswith("RF-")
    assert api.get("/api/v1/admin/payments/?status=NOPE").status_code == 400


def test_manual_payout_and_refund_retry(api, trip, settings):  # noqa: F811
    paid = _paid_booking(trip)
    Payout.objects.filter(booking=paid).update(status=Payout.Status.FAILED, attempts=99)
    payout = Payout.objects.get(booking=paid)
    resp = api.post(f"/api/v1/admin/payouts/{payout.id}/retry/")
    assert resp.status_code == 200 and resp.data["status"] == "SUCCESS"
    assert api.post(f"/api/v1/admin/payouts/{payout.id}/retry/").status_code == 400

    refund = refunds.request_refund(booking=_paid_booking(trip, seat="3"))
    Refund.objects.filter(pk=refund.pk).update(status=Refund.Status.FAILED)
    resp = api.post(f"/api/v1/admin/refunds/{refund.id}/retry/")
    assert resp.status_code == 200 and resp.data["status"] == "SUCCESS"
    assert {"payout.retry", "refund.retry"} <= set(
        AuditLog.objects.values_list("action", flat=True)
    )


def _assert_balanced():
    report = reconciliation_report()
    for row in report["totals"]:
        assert row["balanced"], row
    return report


def test_reconciliation_balances_across_money_scenarios(api, operator, settings):  # noqa: F811
    trip_a = _trip(operator, "R-1")
    trip_b = _trip(operator, "R-2")

    _paid_booking(trip_a, "1")  # payout sent
    _assert_balanced()

    refunds.request_refund(booking=_paid_booking(trip_a, "2"))  # 100% after payout -> debt
    _assert_balanced()

    Trip.objects.filter(pk=trip_b.pk).update(
        departure_datetime=timezone.now() + timedelta(hours=12)
    )
    trip_b.refresh_from_db()
    partial = _paid_booking(trip_b, "1")
    refunds.request_refund(booking=partial)  # partial refund after payout
    _assert_balanced()

    _paid_booking(trip_a, "3")  # next payout recovers the debt
    _assert_balanced()

    settings.PAYOUT_RELEASE_MODE = "AFTER_DEPARTURE"
    held = _paid_booking(trip_a, "4")  # payout held (owed, not sent)
    report = _assert_balanced()
    usd = next(t for t in report["totals"] if t["currency"] == "USD")
    assert D(usd["payouts_owed"]) == D("18.00")

    late = _book(trip_b, "2")  # paid after the trip was cancelled -> auto refund
    payment = _start_payment(late)
    trip_services.cancel_trip(trip=trip_b)
    _webhook(payment.reference)
    report = _assert_balanced()
    assert report["balanced"] is True
    assert Booking.objects.get(pk=held.pk).status == Booking.Status.CONFIRMED

    resp = api.get("/api/v1/admin/reconciliation/")
    assert resp.status_code == 200 and resp.data["balanced"] is True


def test_reconciliation_flags_anomalies(trip):  # noqa: F811
    paid = _paid_booking(trip)
    Payout.objects.filter(booking=paid).delete()  # lost payout
    report = reconciliation_report()
    assert report["balanced"] is False
    assert report["anomalies"]["confirmed_without_payout"] == [paid.reference]

    Payment.objects.create(  # charged, booking not confirmed, no refund
        booking=_book(trip, "4"),
        reference="PAY-ORPHAN",
        provider="mock",
        network="MPESA",
        msisdn="+243990000001",
        amount=D("20.00"),
        currency_id="USD",
        status=Payment.Status.SUCCESS,
    )
    report = reconciliation_report()
    assert "PAY-ORPHAN" in report["anomalies"]["paid_without_seat_or_refund"]
    usd = next(t for t in report["totals"] if t["currency"] == "USD")
    assert usd["balanced"] is False  # 20 collected that nothing accounts for
    payments.reconcile_payouts()
    assert reconciliation_report()["anomalies"]["confirmed_without_payout"] == []


# --- 3.12 audit log ---------------------------------------------------------
def test_audit_log_endpoint(api, trip):  # noqa: F811
    refunds.request_refund(booking=_paid_booking(trip))
    rows = _rows(api.get("/api/v1/admin/audit-log/?action=refund."))
    assert rows[0]["action"] == "refund.create"
    assert rows[0]["data"]["amount"] == "20.00"
    assert rows[0]["actor"] is None  # system/customer action with no admin actor
