import pytest
from rest_framework.test import APIClient

from apps.notifications.models import DeviceToken, Notification
from apps.payments.tests.test_money_flows import (  # noqa: F401
    _clear_redis,
    _paid_booking,
    operator,
    trip,
)

pytestmark = pytest.mark.django_db


def _client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def test_register_device_is_upsert_and_moves_between_users(trip):  # noqa: F811
    booking = _paid_booking(trip)
    customer = booking.customer
    resp = _client(customer).post(
        "/api/v1/notifications/devices/", {"token": "tok-1", "platform": "ANDROID"}
    )
    assert resp.status_code == 201
    again = _client(customer).post(
        "/api/v1/notifications/devices/", {"token": "tok-1", "platform": "ANDROID"}
    )
    assert again.status_code == 200
    other = trip.operator.user  # same phone, different account logs in
    _client(other).post("/api/v1/notifications/devices/", {"token": "tok-1", "platform": "IOS"})
    assert DeviceToken.objects.get(token="tok-1").user == other

    assert _client(other).delete("/api/v1/notifications/devices/?token=tok-1").status_code == 204
    assert not DeviceToken.objects.exists()


def test_booking_confirmation_pushes_to_every_device(trip):  # noqa: F811
    from apps.payments.tests.test_money_flows import _book, _start_payment, _webhook

    booking = _book(trip)
    DeviceToken.objects.create(
        user=booking.customer, token="phone-aaaaaaaaaaaaaaaa", platform="ANDROID"
    )
    DeviceToken.objects.create(
        user=booking.customer, token="tablet-bbbbbbbbbbbbbbb", platform="IOS"
    )
    _webhook(_start_payment(booking).reference)

    pushes = Notification.objects.filter(channel="PUSH", event="BOOKING_CONFIRMED")
    assert sorted(p.to_address for p in pushes) == [
        "phone-aaaaaaaaaaaaaaaa",
        "tablet-bbbbbbbbbbbbbbb",
    ]
    assert all(p.subject == "Booking confirmed" and "Goma" in p.body for p in pushes)
    assert all(p.status == "SENT" for p in pushes)  # console channel in tests


def test_inbox_returns_one_row_per_event(trip):  # noqa: F811
    from apps.payments.tests.test_money_flows import _book, _start_payment, _webhook

    booking = _book(trip)
    booking.customer.email = "t@example.com"
    booking.customer.save()
    DeviceToken.objects.create(
        user=booking.customer, token="phone-aaaaaaaaaaaaaaaa", platform="ANDROID"
    )
    _webhook(_start_payment(booking).reference)

    client = _client(booking.customer)
    every = client.get("/api/v1/notifications/").data["results"]
    assert {n["channel"] for n in every} >= {"EMAIL", "SMS", "PUSH"}
    inbox = client.get("/api/v1/notifications/?inbox=1").data["results"]
    assert len(inbox) == 1 and inbox[0]["channel"] == "PUSH"
