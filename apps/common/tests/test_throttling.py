import pytest
from django.core.cache import cache
from rest_framework.test import APIClient
from rest_framework.throttling import SimpleRateThrottle

pytestmark = pytest.mark.django_db


@pytest.fixture
def low_rates(monkeypatch):
    rates = {
        "login": "3/min",
        "register": "2/min",
        "booking": "2/min",
        "payment": "2/min",
        "otp": "2/min",
        "otp_verify": "2/min",
        "ticket_validate": "2/min",
    }
    monkeypatch.setattr(SimpleRateThrottle, "THROTTLE_RATES", rates)
    cache.clear()
    yield
    cache.clear()


def test_login_is_rate_limited(low_rates):
    client = APIClient()
    codes = [
        client.post(
            "/api/v1/auth/login/", {"phone_number": "+243990000001", "password": "x"}
        ).status_code
        for _ in range(4)
    ]
    assert codes[:3] == [401, 401, 401]
    assert codes[3] == 429


def test_booking_throttle_counts_only_writes(low_rates):
    from django.contrib.auth import get_user_model

    user = get_user_model().objects.create_user(
        phone_number="+243990000002", full_name="T", password="str0ngPass!"
    )
    client = APIClient()
    client.force_authenticate(user=user)
    for _ in range(5):  # reads never throttled
        assert client.get("/api/v1/bookings/").status_code == 200
    codes = [client.post("/api/v1/bookings/", {}, format="json").status_code for _ in range(3)]
    assert codes == [400, 400, 429]
