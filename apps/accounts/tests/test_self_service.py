import re

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts import otp
from apps.common.redis import get_redis

User = get_user_model()
pytestmark = pytest.mark.django_db
PHONE = "+243990000777"


@pytest.fixture(autouse=True)
def _clean_redis():
    get_redis().flushall()
    yield
    get_redis().flushall()


@pytest.fixture
def sms(monkeypatch):
    """Capture SMS bodies instead of sending them."""
    sent = []
    monkeypatch.setattr(otp, "_send_sms", lambda phone, body: sent.append((phone, body)))
    return sent


@pytest.fixture
def user():
    return User.objects.create_user(phone_number=PHONE, full_name="Ariel", password="0ldPassw0rd!")


def _code(sms):
    return re.search(r"\b(\d{6})\b", sms[-1][1]).group(1)


def _auth(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def test_phone_verification(user, sms):
    client = _auth(user)
    assert client.post("/api/v1/auth/phone/verify/request/").status_code == 200
    assert sms[0][0] == PHONE
    bad = client.post("/api/v1/auth/phone/verify/confirm/", {"code": "000000"})
    if _code(sms) != "000000":
        assert bad.status_code == 400
    resp = client.post("/api/v1/auth/phone/verify/confirm/", {"code": _code(sms)})
    assert resp.status_code == 200 and resp.data["phone_verified"] is True
    # single use
    again = client.post("/api/v1/auth/phone/verify/confirm/", {"code": _code(sms)})
    assert again.status_code == 400


def test_resend_cooldown(user, sms):
    client = _auth(user)
    assert client.post("/api/v1/auth/phone/verify/request/").status_code == 200
    assert client.post("/api/v1/auth/phone/verify/request/").status_code == 400
    assert len(sms) == 1


def test_too_many_wrong_attempts_burns_code(user, sms, settings):
    settings.OTP_MAX_ATTEMPTS = 2
    otp.issue_code(purpose=otp.VERIFY_PHONE, phone=PHONE)
    code = _code(sms)
    wrong = "111111" if code != "111111" else "222222"
    for _ in range(2):
        with pytest.raises(Exception, match="incorrect"):
            otp.check_code(purpose=otp.VERIFY_PHONE, phone=PHONE, code=wrong)
    with pytest.raises(Exception, match="Too many"):
        otp.check_code(purpose=otp.VERIFY_PHONE, phone=PHONE, code=code)


def test_code_never_stored_in_plain_text(user, sms):
    otp.issue_code(purpose=otp.RESET_PASSWORD, phone=PHONE)
    stored = get_redis().get(f"easytrip:otp:reset_password:{PHONE}")
    assert _code(sms) not in stored
    from apps.notifications.models import Notification

    assert not Notification.objects.exists()


def test_password_reset_flow(user, sms):
    old_refresh = RefreshToken.for_user(user)
    anon = APIClient()
    resp = anon.post("/api/v1/auth/password/reset/request/", {"phone_number": PHONE})
    assert resp.status_code == 200
    code = _code(sms)

    weak = anon.post(
        "/api/v1/auth/password/reset/confirm/",
        {"phone_number": PHONE, "code": code, "new_password": "123"},
    )
    assert weak.status_code == 400  # validated before the code is consumed

    resp = anon.post(
        "/api/v1/auth/password/reset/confirm/",
        {"phone_number": PHONE, "code": code, "new_password": "N3wPassw0rd!"},
    )
    assert resp.status_code == 200, resp.data
    user.refresh_from_db()
    assert user.check_password("N3wPassw0rd!")
    assert user.phone_verified is True
    assert (
        anon.post("/api/v1/auth/token/refresh/", {"refresh": str(old_refresh)}).status_code == 401
    )
    login = anon.post("/api/v1/auth/login/", {"phone_number": PHONE, "password": "N3wPassw0rd!"})
    assert login.status_code == 200


def test_reset_request_does_not_reveal_unknown_numbers(sms):
    resp = APIClient().post("/api/v1/auth/password/reset/request/", {"phone_number": "+111"})
    assert resp.status_code == 200
    assert sms == []


def test_admin_created_agent_sets_password_via_reset(sms):
    agent = User.objects.create_user(phone_number=PHONE, full_name="Agent", role="AGENT")
    assert not agent.has_usable_password()
    anon = APIClient()
    anon.post("/api/v1/auth/password/reset/request/", {"phone_number": PHONE})
    anon.post(
        "/api/v1/auth/password/reset/confirm/",
        {"phone_number": PHONE, "code": _code(sms), "new_password": "Ag3ntPassw0rd!"},
    )
    agent.refresh_from_db()
    assert agent.check_password("Ag3ntPassw0rd!")


def test_profile_update_and_password_change(user):
    client = _auth(user)
    resp = client.patch("/api/v1/auth/me/", {"full_name": "Ariel A.", "email": "a@x.io"})
    assert resp.status_code == 200 and resp.data["full_name"] == "Ariel A."
    assert client.patch("/api/v1/auth/me/", {"role": "ADMIN"}).data["role"] == "CUSTOMER"

    bad = client.post(
        "/api/v1/auth/password/change/",
        {"current_password": "wrong", "new_password": "N3wPassw0rd!"},
    )
    assert bad.status_code == 400
    ok = client.post(
        "/api/v1/auth/password/change/",
        {"current_password": "0ldPassw0rd!", "new_password": "N3wPassw0rd!"},
    )
    assert ok.status_code == 200
    user.refresh_from_db()
    assert user.check_password("N3wPassw0rd!")
